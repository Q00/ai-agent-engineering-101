import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:4175'
// The normal Vite build empties ../../app. Keep tests away from the running shop.
const outDir = 'node_modules/.tmp/miniapp-test'

export default defineConfig({
  testDir: './tests',
  outputDir: 'node_modules/.tmp/playwright-results',
  use: { baseURL, browserName: 'chromium', locale: 'ko-KR' },
  webServer: {
    command: `vite build --outDir ${outDir} && vite preview --outDir ${outDir} --host 127.0.0.1 --port 4175 --strictPort`,
    url: baseURL,
    reuseExistingServer: false,
  },
})
