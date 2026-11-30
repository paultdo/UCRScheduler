import { spawn } from 'node:child_process'

const root = new URL('../', import.meta.url)
const children = []
let stopping = false
function stop(code = 0) {
  if (stopping) return
  stopping = true
  for (const child of children) child.kill('SIGTERM')
  process.exitCode = code
}
for (const [command, args] of [
  ['uv', ['run', '--project', 'backend', 'uvicorn', 'app.main:app', '--app-dir', 'backend', '--host', '127.0.0.1', '--port', '8000', '--reload', '--reload-dir', 'backend/app']],
  ['npm', ['--prefix', 'frontend', 'run', 'dev', '--', '--host', '127.0.0.1']],
]) {
  const child = spawn(command, args, { cwd: root, stdio: 'inherit' })
  children.push(child)
  child.on('error', (error) => {
    console.error(`Could not start ${command}: ${error.message}. Run npm run setup first.`)
    stop(1)
  })
  child.on('exit', (code) => { if (!stopping) stop(code ?? 1) })
}
process.on('SIGINT', () => stop())
process.on('SIGTERM', () => stop())
