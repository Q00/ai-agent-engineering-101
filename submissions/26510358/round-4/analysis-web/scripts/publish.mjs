// Copy the static export (out/) to ../app/analysis/, replacing what was there. The owner desk serves
// app/analysis/index.html at /analysis; the kit serves the rest (/analysis/_next/...) as plain files.
import {cpSync, rmSync, existsSync} from 'node:fs';
const dst = new URL('../../app/analysis/', import.meta.url);
if (!existsSync(new URL('../out/index.html', import.meta.url))) throw new Error('out/index.html missing: run next build first');
rmSync(dst, {recursive: true, force: true});
cpSync(new URL('../out/', import.meta.url), dst, {recursive: true});
console.log('published to app/analysis/');
