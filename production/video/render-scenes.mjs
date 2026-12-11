import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {bundle} from '@remotion/bundler';
import {openBrowser, renderMedia, selectComposition} from '@remotion/renderer';

const plan = JSON.parse(await readFile(process.argv[2], 'utf8'));
const entryPoint = fileURLToPath(new URL('./src/index.jsx', import.meta.url));
const serveUrl = await bundle({entryPoint, publicDir: plan.assets, onProgress: () => {}});
const browser = await openBrowser('chrome');
try {
  for (const job of plan.jobs) {
    console.log(`Рендер ${job.inputProps.scene.id}`);
    const composition = await selectComposition({
      serveUrl, id: plan.format, inputProps: job.inputProps, puppeteerInstance: browser,
    });
    await renderMedia({
      serveUrl, composition, inputProps: job.inputProps, puppeteerInstance: browser,
      codec: 'h264', pixelFormat: 'yuv420p', muted: true,
      crf: 17, concurrency: 2, outputLocation: job.output,
      isProduction: false, logLevel: 'error',
    });
  }
} finally {
  await browser.close({silent: true});
}
