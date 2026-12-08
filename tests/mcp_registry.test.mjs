import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const server = JSON.parse(readFileSync(join(root, 'server.json'), 'utf8'));

test('publish job uses OIDC only and publishes server.json to the MCP Registry after npm', () => {
  const ci = readFileSync(join(root, '.github', 'workflows', 'ci.yml'), 'utf8');
  const publish = ci.slice(ci.indexOf('\n  publish:'));
  assert.ok(publish.includes('id-token: write'), 'publish job needs id-token: write for OIDC');
  assert.ok(!/NPM_TOKEN|NODE_AUTH_TOKEN/.test(ci), 'no npm token may be referenced');
  assert.ok(!/secrets\.(?!GITHUB_TOKEN)/.test(ci), 'publish job must not need stored secrets');
  assert.match(publish, /MCP_PUBLISHER_VERSION: v\d+\.\d+\.\d+\n/, 'mcp-publisher must be pinned to a release tag');
  assert.ok(publish.includes('cosign verify-blob'), 'mcp-publisher must be verified before it runs');
  assert.ok(publish.includes('mcp-publisher login github-oidc'));
  assert.ok(
    publish.indexOf('npm publish') < publish.indexOf('mcp-publisher publish'),
    'the registry reads the npm package, so npm must be published first',
  );
  assert.ok(publish.includes('/versions/'), 'a version the registry already lists must be skipped');
});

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
