#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

node - <<'JS'
const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const report = {
  status: 'passed',
  setup_command: './environment/setup.sh',
  verify_command: './environment/verify.sh',
  base_image: fs.readFileSync('environment/base-image.lock', 'utf8').trim(),
  tool_versions: {
    node: process.version,
    npm: execFileSync('npm', ['--version'], { encoding: 'utf8' }).trim(),
    chromium: execFileSync(process.env.CHROME_BIN || 'chromium', ['--version'], { encoding: 'utf8' }).trim(),
  },
};
if (!fs.existsSync('node_modules')) throw new Error('node_modules is missing; run ./environment/setup.sh');
fs.mkdirSync('reports', { recursive: true });
fs.writeFileSync('reports/environment_setup.json', `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify(report, null, 2));
JS
