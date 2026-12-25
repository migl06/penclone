// @ts-check
/* A private Python for users who have none (issue #79, decision: docs/decisions.md §16).
 *
 * `penclone setup` needs a Python 3 to build its environment. When the system has no suitable one, penclone downloads one
 * release of uv (https://github.com/astral-sh/uv), checks its SHA-256 against the table below, and lets uv install a managed
 * CPython and create the environment. Everything lands in the penclone data folder ($PENCLONE_HOME/uv), needs no admin rights
 * and changes nothing outside it. Nothing about the user is sent: the only requests are for the fixed URLs below.
 *
 * Pinned on purpose: uv version, the checksum of each archive, and the Python minor version. The uv version also fixes the
 * Python patch release and the checksum of its archive, because uv carries that list inside the binary and refuses an archive
 * that does not match (checked on 0.13.14 against a tampered mirror). To update, see CONTRIBUTING.md ("Updating the pinned uv"). */
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { gunzipSync } from 'node:zlib';

export const UV_VERSION = '0.13.14';
/** The Python minor version that pipeline/requirements.txt is tested with (CI runs 3.12). */
export const PRIVATE_PYTHON = '3.12';
export const UV_RELEASE_URL = `https://github.com/astral-sh/uv/releases/download/${UV_VERSION}`;

/** Release archive and SHA-256 per target, copied from the `sha256.sum` of the uv release (and equal to the digest GitHub shows). */
export const UV_ASSETS = {
  'x86_64-unknown-linux-gnu': { file: 'uv-x86_64-unknown-linux-gnu.tar.gz', sha256: '7102a7a85acbd33cd847451ead0b1e955ce28029e17ddb6bcc2bbc35f8fa2595' },
  'aarch64-unknown-linux-gnu': { file: 'uv-aarch64-unknown-linux-gnu.tar.gz', sha256: '491d65a789c851fd4c05d7bcd053086bcfd0c949f4bacf80dff267da2d2b16bc' },
  'x86_64-unknown-linux-musl': { file: 'uv-x86_64-unknown-linux-musl.tar.gz', sha256: '9d643b9d7195db774996f9d1eaf6a3ca9e0a48dded21572014cc0b24ef551c26' },
  'aarch64-unknown-linux-musl': { file: 'uv-aarch64-unknown-linux-musl.tar.gz', sha256: '1ab3f15aa9ab8bb856dc183edd2348e4e0f6ec26733d89e3ebd1de4f4611c66f' },
  'x86_64-apple-darwin': { file: 'uv-x86_64-apple-darwin.tar.gz', sha256: '6d070845aa31c6733cc1e6e1900ffbbbfbaad6069a5a52a6ce5f745f179c9c3b' },
  'aarch64-apple-darwin': { file: 'uv-aarch64-apple-darwin.tar.gz', sha256: '698daab0890891db80485b6f400c1952b322c651f0a2a0213ce933da91e6a368' },
  'x86_64-pc-windows-msvc': { file: 'uv-x86_64-pc-windows-msvc.zip', sha256: '6590eab7ee7abf178b34ac8213e3b9ecff61c79c04a4f84cc381481cd0269113' },
  'aarch64-pc-windows-msvc': { file: 'uv-aarch64-pc-windows-msvc.zip', sha256: '9324c585d3f3def97fb20f5964bb30c10356243dc814c334e2b053e40ce3078f' },
};

function glibcPresent() {
  try {
    // @ts-ignore: process.report exists in Node 22+; the field is only set on glibc systems
    return Boolean(process.report?.getReport?.().header?.glibcVersionRuntime);
  } catch { return true; }
}

/**
 * The uv release target for this computer, or null when there is no pinned build for it (then only a system Python works).
 * @param {string} [platform] @param {string} [arch] @param {boolean} [glibc] only used on Linux
 */
export function uvTarget(platform = process.platform, arch = process.arch, glibc = platform === 'linux' ? glibcPresent() : true) {
  const cpu = arch === 'x64' ? 'x86_64' : arch === 'arm64' ? 'aarch64' : null;
  if (!cpu) return null;
  if (platform === 'darwin') return `${cpu}-apple-darwin`;
  if (platform === 'win32') return `${cpu}-pc-windows-msvc`;
  if (platform === 'linux') return `${cpu}-unknown-linux-${glibc ? 'gnu' : 'musl'}`;
  return null;
}

const exeName = (platform = process.platform) => (platform === 'win32' ? 'uv.exe' : 'uv');
export const uvPath = (home, platform = process.platform) => join(home, UV_VERSION, exeName(platform));

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');

/** Unpack with the system `tar` (bsdtar on Windows 10+ reads zip too); a verified archive only. A .tar.gz is unzipped in Node first,
 * so a minimal system without `gzip` works. `-o` keeps the
 * files ours: root in a container often may not give them the owner recorded in the archive. */
function unpack(archive, into) {
  const tar = process.platform === 'win32' ? join(process.env.SystemRoot ?? 'C:\\Windows', 'System32', 'tar.exe') : 'tar';
  const r = spawnSync(tar, ['-x', '-o', '-f', archive, '-C', into], { encoding: 'utf8', timeout: 120000 });
  if (r.error || r.status !== 0) throw new Error(`could not unpack ${archive}: ${r.error?.message ?? r.stderr.trim()}`);
}

/**
 * Download the pinned uv for this computer into `home` (a folder inside the penclone data folder) unless it is already there,
 * and return the path of the program. Stops with an Error before anything is written when the checksum does not match.
 * @param {{home: string, target?: string | null, log?: (line: string) => void, base?: string, assets?: typeof UV_ASSETS, fetchImpl?: typeof fetch, platform?: string}} o
 */
export async function ensureUv({ home, target = uvTarget(), log = () => {}, base = UV_RELEASE_URL, assets = UV_ASSETS, fetchImpl = fetch, platform = process.platform }) {
  const exe = uvPath(home, platform);
  if (existsSync(exe)) {
    const r = spawnSync(exe, ['--version'], { encoding: 'utf8', timeout: 30000 });
    if (!r.error && r.status === 0 && r.stdout.includes(UV_VERSION)) return exe;
    rmSync(exe, { force: true });
  }
  const asset = target ? assets[target] : null;
  if (!asset) throw new Error(`there is no pinned uv build for ${process.platform} on ${process.arch}`);
  const url = `${base}/${asset.file}`;
  log(`Downloading uv ${UV_VERSION} (the tool that installs a private Python) from ${url}`);
  let bytes;
  try {
    const res = await fetchImpl(url, { redirect: 'follow', signal: AbortSignal.timeout(180000) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    bytes = Buffer.from(await res.arrayBuffer());
  } catch (e) {
    throw new Error(`could not download ${url}: ${e instanceof Error ? (e.cause instanceof Error ? e.cause.message : e.message) : e}`);
  }
  const got = sha256(bytes);
  if (got !== asset.sha256) {
    throw new Error(`the download of ${asset.file} has the wrong checksum (expected ${asset.sha256}, got ${got}); it was discarded and nothing was installed`);
  }
  mkdirSync(home, { recursive: true });
  const work = mkdtempSync(join(home, '.unpack-'));
  try {
    const gz = asset.file.endsWith('.tar.gz');
    const archive = join(work, gz ? 'uv.tar' : asset.file);
    writeFileSync(archive, gz ? gunzipSync(bytes) : bytes);
    unpack(archive, work);
    const found = [join(work, `uv-${target}`, exeName(platform)), join(work, exeName(platform))].find((f) => existsSync(f));
    if (!found) throw new Error(`${asset.file} does not contain ${exeName(platform)}`);
    mkdirSync(join(home, UV_VERSION), { recursive: true });
    renameSync(found, exe);
    if (platform !== 'win32') chmodSync(exe, 0o755);
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
  const check = spawnSync(exe, ['--version'], { encoding: 'utf8', timeout: 30000 });
  if (check.error || check.status !== 0 || !check.stdout.includes(UV_VERSION)) {
    rmSync(exe, { force: true });
    throw new Error(`the downloaded uv does not start (${check.error?.message ?? check.stderr.trim() ?? check.stdout.trim()})`);
  }
  return exe;
}

/**
 * Create `venv` from a managed CPython that uv installs next to it (only into `home`, never into the user's own uv folders).
 * The environment gets pip, so a later `penclone setup` and `python -m pip` work as in any other environment.
 * @param {{uv: string, home: string, venv: string, log?: (line: string) => void, python?: string}} o
 */
export function createManagedVenv({ uv, home, venv, log = () => {}, python = PRIVATE_PYTHON }) {
  log(`Installing Python ${python} with uv into ${join(home, 'python')} (about 35 MB)`);
  const env = { ...process.env, UV_PYTHON_INSTALL_DIR: join(home, 'python'), UV_CACHE_DIR: join(home, 'cache'), UV_NO_PROGRESS: '1' };
  const r = spawnSync(uv, ['venv', '--python', python, '--managed-python', '--seed', '--no-config', venv], { encoding: 'utf8', env, timeout: 15 * 60 * 1000 });
  if (r.error || r.status !== 0) {
    const tail = `${r.stderr ?? ''}${r.stdout ?? ''}`.trim().split('\n').slice(-4).join('\n');
    throw new Error(`uv could not install Python ${python}: ${tail || r.error?.message}`);
  }
  rmSync(env.UV_CACHE_DIR, { recursive: true, force: true });        // only held the wheel of pip
}
