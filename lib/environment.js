// @ts-check
/* What penclone needs besides Node, how to find it, and how to fix what is missing (issue #60).
 *
 * The pipeline (import, build, report, fill, template add) is Python 3 with numpy, scipy and pillow, plus poppler for PDFs
 * and PNG output. Python is chosen in this order: the PYTHON environment variable, the private environment that
 * `penclone setup` creates in the data directory, the system Python. Nothing here is sent anywhere; `setup` runs
 * `python -m venv` and `pip install -r pipeline/requirements.txt`, which downloads the packages from PyPI. */
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { profilesHome } from '../engine/node.js';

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
  { name: 'matplotlib', module: 'matplotlib', required: false, why: 'the contact sheet image of `penclone report --sheet`' },
];
const POPPLER_TOOLS = ['pdftocairo', 'pdftoppm'];
const POPPLER_WHY = 'reading sample PDFs, scans and worksheets, and PNG output';

/** Directory of the private Python environment made by `penclone setup`. */
export const venvDir = () => join(dirname(profilesHome()), 'venv');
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

/** The command that installs a package of the operating system (`what`: python or poppler). */
export function systemFix(what, platform = process.platform, release = platform === 'linux' ? osRelease() : '') {
  const poppler = what === 'poppler';
  if (platform === 'darwin') return poppler ? 'brew install poppler' : 'brew install python';
  if (platform === 'win32') {
    return poppler
      ? 'scoop install poppler   (or: choco install poppler; Windows is not tested yet, see ' + SELF + '/issues/73)'
      : 'winget install Python.Python.3.12   (Windows is not tested yet, see ' + SELF + '/issues/73)';
  }
  if (/debian|ubuntu/.test(release)) return poppler ? 'sudo apt install poppler-utils' : 'sudo apt install python3 python3-venv';
  if (/fedora|rhel|centos/.test(release)) return poppler ? 'sudo dnf install poppler-utils' : 'sudo dnf install python3';
  if (/arch/.test(release)) return poppler ? 'sudo pacman -S poppler' : 'sudo pacman -S python';
  if (/suse/.test(release)) return poppler ? 'sudo zypper install poppler-tools' : 'sudo zypper install python3';
  if (/alpine/.test(release)) return poppler ? 'sudo apk add poppler-utils' : 'sudo apk add python3';
  return poppler ? 'install poppler (often called poppler-utils) with your package manager' : 'install Python 3 with your package manager';
}

/** The command that installs the Python packages for the Python in use. */
function pipFix(cmd) {
  return cmd.source === 'private environment' || cmd.source === 'system'
    ? 'penclone setup'
    : `"${cmd.exe}" -m pip install -r "${REQUIREMENTS}"`;
}

/**
 * Look at everything penclone needs. Never throws.
 * @returns {{ok: boolean, platform: string, supported: boolean, node: any, python: any, packages: any[], poppler: any[], problems: {part: string, required: boolean, say: string, fix: string}[]}}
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
      : systemFix('python');
    problem('python', true, cmd.source === 'PYTHON' ? `PYTHON is set but "${cmd.exe}" does not start.` : 'Python 3 was not found.', how);
  } else if (tooOld) {
    problem('python', true, `Python ${version} is too old; penclone needs ${MIN_PYTHON.join('.')} or newer.`, systemFix('python'));
  } else {
    const missing = packages.filter((p) => !p.ok && p.required).map((p) => p.name);
    if (missing.length) problem('python-packages', true, `Python packages missing: ${missing.join(', ')}.`, pipFix(cmd));
    for (const p of packages.filter((q) => !q.ok && !q.required)) {
      problem('python-packages-optional', false, `Optional Python package ${p.name} is missing; it is used for ${PACKAGES.find((x) => x.name === p.name)?.why}.`, pipFix(cmd));
    }
  }

  const poppler = POPPLER_TOOLS.map((name) => ({ name, ok: !spawnSync(name, ['-v'], { timeout: 15000 }).error }));
  const absent = poppler.filter((t) => !t.ok).map((t) => t.name);
  if (absent.length) problem('poppler', true, `poppler is missing (${absent.join(', ')}); it is needed for ${POPPLER_WHY}.`, systemFix('poppler'));

  const supported = process.platform !== 'win32';
  if (!supported) problem('platform', false, 'Windows is not tested yet; some steps may not work.', `use WSL, or follow ${SELF}/issues/73`);
  return {
    ok: !problems.some((p) => p.required), platform: process.platform, supported,
    node: { version: process.versions.node, ok: nodeOk }, python, packages, poppler, problems,
  };
}

/** One line for people: what was found. */
export function describeEnvironment(env) {
  const bits = [`Node ${env.node.version}`];
  bits.push(env.python.found ? `Python ${env.python.version} (${env.python.source === 'system' ? 'system' : env.python.source})` : 'Python missing');
  bits.push(...env.packages.map((p) => (p.ok ? p.name : `${p.name} missing`)));
  bits.push(env.poppler.every((t) => t.ok) ? 'poppler' : 'poppler missing');
  return bits.join(', ');
}

const passed = new Set();
const stop = (say, fix) => { throw Object.assign(new Error(`${say} Fix: ${fix}`), { code: 'PENCLONE_ENVIRONMENT', fix }); };

/** Stop when poppler is missing; `what` finishes the sentence "needed to ...". */
export function requirePoppler(what) {
  if (passed.has('poppler')) return;
  const absent = POPPLER_TOOLS.filter((name) => spawnSync(name, ['-v'], { timeout: 15000 }).error);
  if (absent.length) stop(`poppler (${absent.join(', ')}) is missing; needed to ${what}.`, systemFix('poppler'));
  passed.add('poppler');
}

/**
 * Stop before anything is changed when the pieces a Python step needs are not there.
 * @param {{packages?: string[], poppler?: boolean, what: string}} needs
 */
export function requireEnvironment({ packages = [], poppler = false, what }) {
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
  if (poppler) requirePoppler(what);
}

/** What a pipeline script needs, so a missing piece stops the command before it changes a profile. */
export function needsOf(script, args) {
  const name = script.split(/[\\/]/).pop();
  const core = ['numpy', 'scipy', 'pillow'];
  const after = (flag) => args[args.indexOf(flag) + 1];
  const isPdf = (f) => typeof f === 'string' && /\.pdf$/i.test(f);
  if (name === 'make_sheet.py') return { packages: [], what: 'write a sample sheet' };
  if (name === 'profiles.py') {
    const sub = args[0];
    if (sub === 'add-sample') return { packages: core, poppler: isPdf(after('--pdf')) || profileHasPdf(args[1]), what: 'import a written sample sheet' };
    if (sub === 'build') return { packages: core, poppler: profileHasPdf(args[1]), what: 'build a profile from its samples' };
    if (sub === 'remove-source') return { packages: core, poppler: profileHasPdf(args[1]), what: 'rebuild a profile without that sheet' };
    return { packages: [], what: 'manage profiles' };
  }
  if (name === 'scan_paper.py') return { packages: core, poppler: isPdf(after('--input')), what: 'measure a scanned page' };
  if (name === 'glyph_report.py') return { packages: [...core, ...(args.includes('--sheet') ? ['matplotlib'] : [])], what: 'report on a profile' };
  return { packages: core, what: `run ${name}` };
}

function profileHasPdf(profile) {
  try {
    const P = JSON.parse(readFileSync(join(profilesHome(), profile, 'profile.json'), 'utf8'));
    return (P.sources ?? []).some((s) => /\.pdf$/i.test(s.file ?? 'written.pdf'));
  } catch { return false; }
}

/**
 * Create the private Python environment and install the packages into it.
 * @param {{python?: string, force?: boolean, log?: (line: string) => void}} [o]
 */
export function setup({ python, force = false, log = () => {} } = {}) {
  if (process.env.PYTHON && !python) {
    const env = inspectEnvironment();
    log(`PYTHON is set, so penclone uses ${env.python.command} and no private environment is made.`);
    if (env.problems.some((p) => p.part === 'python-packages')) {
      log(`Install the packages there yourself: "${process.env.PYTHON}" -m pip install -r "${REQUIREMENTS}"`);
    }
    return env;
  }
  const base = python ? { exe: python, args: [], source: /** @type {const} */ ('system') } : systemPython();
  const version = run(base, ['-c', 'import sys; print(sys.version_info[0], sys.version_info[1])']);
  if (version.error || version.status !== 0) {
    throw new Error(`Python 3 was not found${python ? ` ("${python}" does not start)` : ''}. Fix: ${systemFix('python')}, then run: penclone setup`);
  }
  const [major, minor] = version.stdout.trim().split(' ').map(Number);
  if (major < MIN_PYTHON[0] || (major === MIN_PYTHON[0] && minor < MIN_PYTHON[1])) {
    throw new Error(`Python ${major}.${minor} is too old; penclone needs ${MIN_PYTHON.join('.')} or newer. Fix: ${systemFix('python')}, then run: penclone setup`);
  }
  const target = venvDir();
  if (force && existsSync(target)) rmSync(target, { recursive: true, force: true });
  if (!existsSync(venvPython())) {
    log(`Creating the private Python environment in ${target}`);
    const made = run(base, ['-m', 'venv', target]);
    if (made.error || made.status !== 0) {
      rmSync(target, { recursive: true, force: true });
      const why = `${made.stderr ?? ''}${made.stdout ?? ''}`.trim().split('\n').pop() ?? '';
      throw new Error(`Could not create the environment: ${why || made.error?.message}. Fix: ${/ensurepip|venv/i.test(why) && process.platform === 'linux' ? 'sudo apt install python3-venv (or the venv package of your distribution)' : 'check that this Python can run "python -m venv"'}, then run: penclone setup`);
    }
  }
  log('Installing numpy, scipy, pillow and matplotlib from PyPI (this can take a minute)');
  const pip = spawnSync(venvPython(), ['-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '-r', REQUIREMENTS], { encoding: 'utf8', timeout: 20 * 60 * 1000 });
  if (pip.error || pip.status !== 0) {
    const tail = `${pip.stderr ?? ''}${pip.stdout ?? ''}`.trim().split('\n').slice(-6).join('\n');
    throw new Error(`pip could not install the packages (no network, or no wheels for Python ${major}.${minor}?):\n${tail}\nFix the cause and run: penclone setup`);
  }
  return inspectEnvironment();
}
