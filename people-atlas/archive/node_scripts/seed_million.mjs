import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { homedir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const config = Object.fromEntries(readFileSync(path.join(root, '.env'), 'utf8').split(/\r?\n/).filter(Boolean).map((line) => {
  const index = line.indexOf('=');
  return [line.slice(0, index), line.slice(index + 1)];
}));
if (!config.ORACLE_PASSWORD) throw new Error('ORACLE_PASSWORD is missing from .env');

const seed = readFileSync(path.join(root, 'sql', 'seed_global_million.sql'), 'utf8');
const sql = `SET DEFINE OFF\nSET FEEDBACK ON\nSET TIMING ON\nWHENEVER SQLERROR EXIT SQL.SQLCODE\nALTER SESSION SET CONTAINER = FREEPDB1;\nCONNECT people_app/"${config.ORACLE_PASSWORD}"@localhost:1521/FREEPDB1\n${seed}\nEXIT\n`;
const dockerSocket = `unix://${path.join(homedir(), '.colima', 'default', 'docker.sock')}`;
const result = spawnSync('docker', ['--context', 'colima', 'exec', '-i', '-u', 'oracle', 'oracle-free', 'sqlplus', '-s', '/ as sysdba'], { input: sql, encoding: 'utf8', cwd: root, maxBuffer: 8 * 1024 * 1024, env: { ...process.env, DOCKER_HOST: dockerSocket } });
if (result.stdout) process.stdout.write(result.stdout);
if (result.stderr) process.stderr.write(result.stderr);
if (result.error) throw result.error;
if (result.status !== 0) process.exit(result.status || 1);
