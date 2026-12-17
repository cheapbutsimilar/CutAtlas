import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'

const port = 18876
const baseURL = 'http://127.0.0.1:' + port
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  fullyParallel: false,
  timeout: 45000,
  expect: { timeout: 10000 },
  reporter: 'list',
  use: {
    baseURL,
    channel: process.env.CUTATLAS_TEST_BROWSER || 'chrome',
    headless: true,
    colorScheme: 'dark',
    locale: 'ko-KR',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: python + ' -m tools.e2e_server ' + port,
    cwd: resolve(process.cwd(), '..'),
    url: baseURL + '/api/stats',
    reuseExistingServer: false,
    timeout: 90000,
    stdout: 'pipe',
    stderr: 'pipe',
  },
})
