import { randomBytes } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { homedir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const envPath = path.join(root, '.env');
let config = {};
try {
  for (const line of readFileSync(envPath, 'utf8').split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (match) config[match[1]] = match[2].replace(/^(["'])(.*)\1$/, '$2');
  }
} catch (error) { if (error.code !== 'ENOENT') throw error; }

config.PORT ||= '3001';
config.ORACLE_USER = 'people_app';
config.ORACLE_PASSWORD ||= `Atlas_${randomBytes(18).toString('hex')}!a7`;
config.ORACLE_PWD ||= `Oracle_${randomBytes(18).toString('hex')}!a7`;
config.ORACLE_CONNECT_STRING ||= '127.0.0.1:1521/FREEPDB1';
writeFileSync(envPath, `${Object.entries(config).map(([key, value]) => `${key}=${value}`).join('\n')}\n`, { mode: 0o600 });

const schema = readFileSync(path.join(root, 'sql', 'classic_schema.sql'), 'utf8');
const sql = `SET DEFINE OFF\nWHENEVER SQLERROR EXIT SQL.SQLCODE\nALTER SESSION SET CONTAINER = FREEPDB1;\nCREATE TABLESPACE USERS DATAFILE '/opt/oracle/oradata/FREE/FREEPDB1/users01.dbf' SIZE 100M AUTOEXTEND ON NEXT 20M MAXSIZE 1G;\nCREATE USER people_app IDENTIFIED BY "${config.ORACLE_PASSWORD}" DEFAULT TABLESPACE USERS;\nGRANT CREATE SESSION, CREATE TABLE TO people_app;\nALTER USER people_app QUOTA UNLIMITED ON USERS;\nCONNECT people_app/"${config.ORACLE_PASSWORD}"@localhost:1521/FREEPDB1\n${schema}\nEXIT\n`;
const socket = `unix://${path.join(homedir(), '.colima', 'default', 'docker.sock')}`;
const result = spawnSync('docker', ['--context', 'colima', 'exec', '-i', '-u', 'oracle', 'oracle-free', 'sqlplus', '-s', '/ as sysdba'], { input: sql, encoding: 'utf8', cwd: root, maxBuffer: 8 * 1024 * 1024, env: { ...process.env, DOCKER_HOST: socket } });
if (result.stdout) process.stdout.write(result.stdout);
if (result.stderr) process.stderr.write(result.stderr);
if (result.error) throw result.error;
if (result.status !== 0) process.exit(result.status || 1);
console.log('Created PEOPLE_APP and loaded the sample EMPLOYEES / DEPARTMENTS tables.');
