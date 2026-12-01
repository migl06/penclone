import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const server = JSON.parse(readFileSync(join(root, 'server.json'), 'utf8'));

test('MCP Registry manifest matches package.json metadata', () => {
  assert.equal(pkg.mcpName, 'io.github.migl06/penclone');
  assert.equal(server.name, pkg.mcpName);
  assert.equal(server.version, pkg.version);
  assert.equal(server.websiteUrl, pkg.homepage);

  assert.ok(Array.isArray(server.packages) && server.packages.length > 0);
  const npmPkg = server.packages.find((entry) => entry.registryType === 'npm');
  assert.ok(npmPkg, 'server.json must declare an npm package');
  assert.equal(npmPkg.identifier, pkg.name);
  assert.equal(npmPkg.version, pkg.version);
  assert.equal(npmPkg.transport?.type, 'stdio');
  assert.ok(
    npmPkg.packageArguments?.some((arg) => arg.type === 'positional' && arg.value === 'mcp'),
    'server.json npm package must pass the mcp subcommand',
  );
});
