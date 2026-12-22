// @ts-check
/* What penclone needs besides Node, how to find it, and how to fix what is missing (issue #60).
 *
 * The pipeline (import, build, report, fill, template add) is Python 3 with numpy, scipy, pillow and pypdfium2 (PDFium, for
 * reading PDFs). There is nothing else to install: PNG output is made in Node (engine/preview.js). Python is chosen in this order: the PYTHON environment variable, the private environment that
 * `penclone setup` creates in the data directory, the system Python. Nothing here is sent anywhere; `setup` runs
 * `python -m venv` and `pip install -r pipeline/requirements.txt`, which downloads the packages from PyPI. When the system has
 * no suitable Python, `setup` first downloads a pinned uv and lets it install a private Python (lib/uv.js, issue #79). */
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { profilesHome } from '../engine/node.js';
import { PRIVATE_PYTHON, UV_VERSION, createManagedVenv, ensureUv, uvTarget } from './uv.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SELF = 'https://github.com/migl06/penclone';

/** Oldest Python that numpy and scipy still ship wheels for (assumption; CI tests 3.12). */
export const MIN_PYTHON = [3, 9];
export const REQUIREMENTS = join(ROOT, 'pipeline', 'requirements.txt');

/** pip name, module to import, and what needs it. `required: false` only limits an optional feature. */
export const PACKAGES = [
  { name: 'numpy', module: 'numpy', required: true },
  { name: 'scipy', module: 'scipy', required: true },
  { name: 'pillow', module: 'PIL', required: true },
  { name: 'pypdfium2', module: 'pypdfium2', required: true },
  { name: 'matplotlib', module: 'matplotlib', required: false, why: 'the contact sheet image of `penclone report --sheet`' },
];

/** Directory of the private Python environment made by `penclone setup`. */
export const venvDir = () => join(dirname(profilesHome()), 'venv');
/** Folder of the downloaded uv, the Python it installs and its cache; deleting it (and `venv`) removes everything setup added. */
export const uvHome = () => join(dirname(profilesHome()), 'uv');
const venvPython = () => (process.platform === 'win32' ? join(venvDir(), 'Scripts', 'python.exe') : join(venvDir(), 'bin', 'python'));

/** @typedef {{exe: string, args: string[], source: 'PYTHON' | 'private environment' | 'system'}} PythonCommand */

const PROBE = [
  'import json, sys',
  'from importlib import util',
  'try:',
  '    from importlib import metadata',
  'except ImportError:',
  '    metadata = None',
  'def version(dist):',
  '    try:',
  '        return metadata.version(dist)',
  '    except Exception:',
  '        return None',
  'mods = ' + JSON.stringify(Object.fromEntries(PACKAGES.map((p) => [p.name, p.module]))),
  'print(json.dumps({"executable": sys.executable, "version": list(sys.version_info[:3]),',
  '                  "packages": {n: {"ok": util.find_spec(m) is not None, "version": version(n)} for n, m in mods.items()}}))',
].join('\n');

const run = (cmd, args, o = {}) => spawnSync(cmd.exe, [...cmd.args, ...args], { encoding: 'utf8', timeout: 60000, ...o });

/** The Python penclone uses right now. */
export function pythonCommand() {
  if (process.env.PYTHON) return { exe: process.env.PYTHON, args: [], source: 'PYTHON' };
  if (existsSync(venvPython())) return { exe: venvPython(), args: [], source: 'private environment' };
  return systemPython();
}

/** First system Python that starts (the Windows launcher `py -3`, then `python`, on other systems `python3`, then `python`). */
export function systemPython() {
  const candidates = process.platform === 'win32'
    ? [['py', ['-3']], ['python', []], ['python3', []]]
    : [['python3', []], ['python', []]];
  for (const [exe, args] of candidates) {
    const cmd = { exe, args, source: /** @type {const} */ ('system') };
    if (!run(cmd, ['--version']).error) return cmd;
  }
  return { exe: candidates[0][0], args: candidates[0][1], source: /** @type {const} */ ('system') };
}

function osRelease() {
  try {
    const text = readFileSync('/etc/os-release', 'utf8');
    const get = (k) => (text.match(new RegExp(`^${k}=(.*)$`, 'm'))?.[1] ?? '').replace(/"/g, '').toLowerCase();
    return `${get('ID')} ${get('ID_LIKE')}`;
  } catch { return ''; }
}

/** The command that installs Python 3 with the package manager of the operating system. */
export function systemFix(platform = process.platform, release = platform === 'linux' ? osRelease() : '') {
  if (platform === 'darwin') return 'brew install python';
  if (platform === 'win32') return 'winget install Python.Python.3.12   (then open a new terminal)';
  if (/debian|ubuntu/.test(release)) return 'sudo apt install python3 python3-venv';
  if (/fedora|rhel|centos/.test(release)) return 'sudo dnf install python3';
  if (/arch/.test(release)) return 'sudo pacman -S python';
  if (/suse/.test(release)) return 'sudo zypper install python3';
  if (/alpine/.test(release)) return 'sudo apk add python3';
  return 'install Python 3 with your package manager';
}

/** What fixes a missing or too old Python: `penclone setup` downloads a private one where a pinned uv exists, else the system command. */
const installPythonFix = () => (uvTarget() ? 'penclone setup' : systemFix());

/** The command that installs the Python packages for the Python in use. */
function pipFix(cmd) {
  return cmd.source === 'private environment' || cmd.source === 'system'
    ? 'penclone setup'
    : `"${cmd.exe}" -m pip install -r "${REQUIREMENTS}"`;
}

/**
 * Look at everything penclone needs. Never throws.
 * @returns {{ok: boolean, platform: string, supported: boolean, node: any, python: any, packages: any[], problems: {part: string, required: boolean, say: string, fix: string}[]}}
 */
export function inspectEnvironment() {
  const problems = [];
  const problem = (part, required, say, fix) => problems.push({ part, required, say, fix });

  const engines = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8')).engines?.node ?? '';
  const minNode = Math.min(...(engines.match(/\d+/g) ?? ['18']).map(Number));
  const nodeOk = Number(process.versions.node.split('.')[0]) >= minNode;
  if (!nodeOk) problem('node', true, `Node.js ${process.versions.node} is too old; penclone needs ${minNode} or newer.`, 'install a current Node.js from https://nodejs.org');

  const cmd = pythonCommand();
  const probe = run(cmd, ['-c', PROBE]);
  let found = false, version = null, executable = null, packages = PACKAGES.map((p) => ({ name: p.name, required: p.required, ok: false, version: null }));
  if (!probe.error && probe.status === 0) {
    try {
      const info = JSON.parse(probe.stdout);
      found = true;
      version = info.version.join('.');
      executable = info.executable;
      packages = PACKAGES.map((p) => ({ name: p.name, required: p.required, ok: info.packages[p.name].ok, version: info.packages[p.name].version }));
    } catch { /* treated as not found below */ }
  }
  const tooOld = found && (Number(version.split('.')[0]) < MIN_PYTHON[0] || (Number(version.split('.')[0]) === MIN_PYTHON[0] && Number(version.split('.')[1]) < MIN_PYTHON[1]));
  const python = { found, source: cmd.source, command: [cmd.exe, ...cmd.args].join(' '), executable, version, ok: found && !tooOld };
  if (!found) {
    const how = cmd.source === 'PYTHON'
      ? `the PYTHON variable points to "${cmd.exe}", which does not run Python 3; fix or unset it`
      : installPythonFix();
    problem('python', true, cmd.source === 'PYTHON' ? `PYTHON is set but "${cmd.exe}" does not start.` : 'Python 3 was not found.', how);
  } else if (tooOld) {
    problem('python', true, `Python ${version} is too old; penclone needs ${MIN_PYTHON.join('.')} or newer.`, cmd.source === 'PYTHON' ? systemFix() : installPythonFix());
  } else {
    const missing = packages.filter((p) => !p.ok && p.required).map((p) => p.name);
    if (missing.length) problem('python-packages', true, `Python packages missing: ${missing.join(', ')}.`, pipFix(cmd));
    for (const p of packages.filter((q) => !q.ok && !q.required)) {
      problem('python-packages-optional', false, `Optional Python package ${p.name} is missing; it is used for ${PACKAGES.find((x) => x.name === p.name)?.why}.`, pipFix(cmd));
    }
  }

  const supported = true;                       // Windows runs the whole user flow in CI (#73)
  return {
    ok: !problems.some((p) => p.required), platform: process.platform, supported,
    node: { version: process.versions.node, ok: nodeOk }, python, packages, problems,
  };
}

/** One line for people: what was found. */
export function describeEnvironment(env) {
  const bits = [`Node ${env.node.version}`];
  bits.push(env.python.found ? `Python ${env.python.version} (${env.python.source === 'system' ? 'system' : env.python.source})` : 'Python missing');
  bits.push(...env.packages.map((p) => (p.ok ? p.name : `${p.name} missing`)));
  return bits.join(', ');
}

const passed = new Set();
const stop = (say, fix) => { throw Object.assign(new Error(`${say} Fix: ${fix}`), { code: 'PENCLONE_ENVIRONMENT', fix }); };

/**
 * Stop before anything is changed when the pieces a Python step needs are not there.
 * @param {{packages?: string[], what: string}} needs
 */
export function requireEnvironment({ packages = [], what }) {
  const cmd = pythonCommand();
  const key = `${cmd.exe} ${cmd.args.join(' ')}|${packages.join(',')}`;
  if (!passed.has(key)) {
    const env = inspectEnvironment();
    const python = env.problems.find((p) => p.part === 'python');
    if (python) stop(`${python.say} It is needed to ${what}.`, python.fix);
    const missing = env.packages.filter((p) => packages.includes(p.name) && !p.ok).map((p) => p.name);
    if (missing.length) stop(`Python package${missing.length > 1 ? 's' : ''} ${missing.join(', ')} ${missing.length > 1 ? 'are' : 'is'} missing; needed to ${what}.`, pipFix(cmd));
    passed.add(key);
  }
}

/** What a pipeline script needs, so a missing piece stops the command before it changes a profile. */
export function needsOf(script, args) {
  const name = script.split(/[\\/]/).pop();
  const core = ['numpy', 'scipy', 'pillow'];
  const withPdf = (pdf) => (pdf ? [...core, 'pypdfium2'] : core);
  const after = (flag) => args[args.indexOf(flag) + 1];
  const isPdf = (f) => typeof f === 'string' && /\.pdf$/i.test(f);
  if (name === 'make_sheet.py') return { packages: [], what: 'write a sample sheet' };
  if (name === 'profiles.py') {
    const sub = args[0];
    if (sub === 'add-sample') return { packages: withPdf(isPdf(after('--pdf')) || profileHasPdf(args[1])), what: 'import a written sample sheet' };
    if (sub === 'add-notes') return { packages: withPdf(isPdf(after('--file')) || profileHasPdf(args[1])), what: 'import your own notes' };
    if (sub === 'build') return { packages: withPdf(profileHasPdf(args[1])), what: 'build a profile from its samples' };
    if (sub === 'remove-source') return { packages: withPdf(profileHasPdf(args[1])), what: 'rebuild a profile without that sheet' };
    return { packages: [], what: 'manage profiles' };
  }
  if (name === 'scan_paper.py') return { packages: withPdf(isPdf(after('--input'))), what: 'measure a scanned page' };
  if (name === 'glyph_report.py') return { packages: [...core, ...(args.includes('--sheet') ? ['matplotlib'] : [])], what: 'report on a profile' };
  return { packages: core, what: `run ${name}` };
}

function profileHasPdf(profile) {
  try {
    const P = JSON.parse(readFileSync(join(profilesHome(), profile, 'profile.json'), 'utf8'));
    return (P.sources ?? []).some((s) => /\.pdf$/i.test(s.file ?? 'written.pdf'));
  } catch { return false; }
}

/** Why a Python cannot build the environment, or null when it can. */
function unusableReason(base, named) {
  const version = run(base, ['-c', 'import sys; print(sys.version_info[0], sys.version_info[1])']);
  if (version.error || version.status !== 0) return `Python 3 was not found${named ? ` ("${named}" does not start)` : ''}.`;
  const [major, minor] = version.stdout.trim().split(' ').map(Number);
  if (major < MIN_PYTHON[0] || (major === MIN_PYTHON[0] && minor < MIN_PYTHON[1])) {
    return `Python ${major}.${minor} is too old; penclone needs ${MIN_PYTHON.join('.')} or newer.`;
  }
  return null;
}

/** `python -m venv`; throws with the reason and the fix when this Python cannot make one. */
function createSystemVenv(base, target) {
  const made = run(base, ['-m', 'venv', target]);
  if (made.error || made.status !== 0) {
    rmSync(target, { recursive: true, force: true });
    const said = `${made.stderr ?? ''}${made.stdout ?? ''}`.trim();
    if (DISK_FULL.test(said)) throw diskFull();
    const why = said.split('\n').pop() ?? '';
    throw new Error(`Could not create the environment: ${why || made.error?.message}. Fix: ${/ensurepip|venv/i.test(why) && process.platform === 'linux' ? 'sudo apt install python3-venv (or the venv package of your distribution)' : 'check that this Python can run "python -m venv"'}, then run: penclone setup`);
  }
}

/** What a full disk or a used-up quota looks like in the output of pip, uv, tar and Node. */
const DISK_FULL = /no space left on device|disk quota exceeded|not enough space on the disk|ENOSPC|EDQUOT/i;
const diskFull = () => new Error(`The disk is full: penclone's Python environment needs about 500 MB in ${dirname(venvDir())} and in the temporary folder ${tmpdir()}. `
  + 'Fix: free some space (or set PENCLONE_HOME, or TMPDIR, to a folder on a bigger disk), then run: penclone setup');

/** Install pipeline/requirements.txt into the private environment, from wheels only (a source build would take minutes or fail). */
function installPackages(log) {
  log('Installing numpy, scipy, pillow, pypdfium2 and matplotlib from PyPI (this can take a minute)');
  const pip = spawnSync(venvPython(), ['-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '--only-binary=:all:', '-r', REQUIREMENTS], { encoding: 'utf8', timeout: 20 * 60 * 1000 });
  if (pip.error || pip.status !== 0) {
    const said = `${pip.stderr ?? ''}${pip.stdout ?? ''}`.trim();
    if (DISK_FULL.test(said)) throw diskFull();
    const tail = said.split('\n').slice(-6).join('\n');
    throw new Error(`pip could not install the packages (no network, or no wheels for this Python?):\n${tail}`);
  }
}

/**
 * Create the private Python environment and install the packages into it. The Python comes from, in this order: `python` (the
 * `--python` option, no other is tried), the system, and a private CPython that a pinned uv installs (issue #79). `managed`
 * skips the system Python. Only the downloads named in SECURITY.md happen, and every one is pinned or checksummed.
 * @param {{python?: string, force?: boolean, managed?: boolean, log?: (line: string) => void, uvOptions?: object}} [o]
 */
export async function setup({ python, force = false, managed = false, log = () => {}, uvOptions = {} } = {}) {
  if (process.env.PYTHON && !python) {
    const env = inspectEnvironment();
    log(`PYTHON is set, so penclone uses ${env.python.command} and no private environment is made.`);
    if (env.problems.some((p) => p.part === 'python-packages')) {
      log(`Install the packages there yourself: "${process.env.PYTHON}" -m pip install -r "${REQUIREMENTS}"`);
    }
    return env;
  }
  if (python && managed) throw new Error('--python and --managed exclude each other: one names a Python, the other downloads one.');
  const target = venvDir();
  if (force && existsSync(target)) rmSync(target, { recursive: true, force: true });
  if (existsSync(venvPython())) {
    try { installPackages(log); } catch (e) { throw /^The disk is full/.test(e.message) ? e : new Error(`${e.message}\nFix the cause and run: penclone setup`); }
    return inspectEnvironment();
  }

  const skipped = [];                                   // why the system Python was not used, for the message if the private one fails too
  if (!managed) {
    const base = python ? { exe: python, args: [], source: /** @type {const} */ ('system') } : systemPython();
    const reason = unusableReason(base, python);
    if (reason) {
      if (python) throw new Error(`${reason} Fix: ${systemFix()}, then run: penclone setup`);
      skipped.push(reason);
    } else {
      try {
        log(`Creating the private Python environment in ${target}`);
        createSystemVenv(base, target);
        installPackages(log);
        return inspectEnvironment();
      } catch (e) {
        rmSync(target, { recursive: true, force: true });
        if (/^The disk is full/.test(e.message)) throw e;      // a private Python would need even more space
        if (python) throw new Error(`${e.message}\nFix the cause and run: penclone setup`);
        const [first, ...said] = String(e.message).split('\n');            // what failed, and the last line of what pip said
        skipped.push(said.length ? `${first} ${said.at(-1)}` : first);
        log(`The system Python could not be used (${skipped.at(-1)}); trying a private Python instead.`);
      }
    }
  }

  try {
    if (!uvTarget() && !uvOptions.target) throw new Error(`there is no pinned uv build for ${process.platform} on ${process.arch}`);
    if (skipped.length) log(`${skipped[0]} penclone sets up a private Python instead.`);
    const home = uvHome();
    const uv = await ensureUv({ home, log, ...uvOptions });
    log(`Creating the private Python environment in ${target}`);
    createManagedVenv({ uv, home, venv: target, log });
    installPackages(log);
  } catch (e) {
    rmSync(target, { recursive: true, force: true });
    if (/^The disk is full/.test(e.message)) throw e;
    if (DISK_FULL.test(e.message)) throw diskFull();
    const before = skipped.length ? `${skipped.join(' ')} ` : '';
    throw new Error(`${before}A private Python could not be set up: ${e.message}\nFix: connect to the internet and run \`penclone setup\` again, or install Python yourself (${systemFix()}) and run it again. \`penclone setup --python PATH\` or the PYTHON variable use a Python you already have.`);
  }
  return inspectEnvironment();
}
