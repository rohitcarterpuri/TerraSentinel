const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const candidates = process.platform === 'win32'
  ? [
      path.join(root, 'backend', 'venv', 'Scripts', 'python.exe'),
      path.join(root, 'backend', '.venv', 'Scripts', 'python.exe'),
    ]
  : [
      path.join(root, 'backend', 'venv', 'bin', 'python'),
      path.join(root, 'backend', '.venv', 'bin', 'python'),
    ];

const python = candidates.find((candidate) => fs.existsSync(candidate))
  || (process.platform === 'win32' ? 'python' : 'python3');

const result = spawnSync(
  python,
  ['-m', 'pytest', 'backend/tests', '-q'],
  { cwd: root, stdio: 'inherit' },
);

if (result.error) {
  console.error(`Unable to run backend tests with ${python}: ${result.error.message}`);
  process.exit(1);
}

process.exit(result.status ?? 1);
