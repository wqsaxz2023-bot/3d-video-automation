// 场景版验收：完整解码、首中尾抽帧、浏览器实际播放、编辑器预览与导出镜头逐像素一致性、场景选择/参数保存后重开保留。
// 用法：node tools/scene_accept.mjs <jobId> <输出目录>
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync, execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const BASE = 'http://127.0.0.1:5273';
const [jobId, outRel] = process.argv.slice(2);
const OUT = path.resolve(ROOT, outRel); fs.mkdirSync(OUT, { recursive: true });
const FFD = path.join(ROOT, 'node_modules/@remotion/compositor-darwin-arm64');
const env = { ...process.env, DYLD_LIBRARY_PATH: FFD };
const ff = (args) => spawnSync(path.join(FFD, 'ffmpeg'), args, { env, encoding: 'utf8' });
/** 解码为 540×960 RGB（工程内 FFmpeg 无 psnr/select 滤镜：用精确 seek + rawvideo，在 Node 里算 PSNR） */
const rgb = (args) => spawnSync(path.join(FFD, 'ffmpeg'), ['-v', 'error', ...args, '-vf', 'scale=540:960', '-frames:v', '1', '-f', 'image2pipe', '-c:v', 'rawvideo', '-pix_fmt', 'rgb24', '-'], { env, maxBuffer: 1 << 26 }).stdout;
const psnrOf = (x, y) => { let se = 0; const n = Math.min(x.length, y.length); for (let i = 0; i < n; i++) { const d = x[i] - y[i]; se += d * d; } const mse = se / n; return mse === 0 ? 99 : 10 * Math.log10((255 * 255) / mse); };
const job = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/jobs', jobId + '.json'), 'utf8'));
const mp4 = path.join(ROOT, 'output', job.output);
const R = { job: jobId, file: mp4, checks: [] };
const add = (name, ok, detail) => { R.checks.push({ name, ok, detail }); console.log(`${ok ? '✓' : '✗'} ${name} ${detail}`); };

// 1) ffprobe + 完整解码（逐帧解码到 null，捕获任何解码错误）
const probe = JSON.parse(execFileSync(path.join(FFD, 'ffprobe'), ['-v', 'error', '-count_frames', '-show_streams', '-show_format', '-of', 'json', mp4], { env }).toString());
const v = probe.streams.find((s) => s.codec_type === 'video'), a = probe.streams.find((s) => s.codec_type === 'audio');
add('宽高', v.width === 1080 && v.height === 1920 || job.settings.resolution !== '1080p', `${v.width}×${v.height}`);
add('帧率', v.r_frame_rate === `${job.settings.fps}/1`, v.r_frame_rate);
add('时长', Math.abs(parseFloat(v.duration) - job.project.duration) < 0.05, `${v.duration}s`);
add('帧数', +v.nb_read_frames === Math.round(job.project.duration * job.settings.fps), `${v.nb_read_frames} 帧`);
add('音频', !!a, a ? `${a.codec_name} ${a.sample_rate}Hz ${parseFloat(a.duration).toFixed(3)}s` : '无');
const dec = ff(['-v', 'error', '-i', mp4, '-c:v', 'rawvideo', '-c:a', 'pcm_s16le', '-f', 'null', '-']);
add('完整解码', dec.status === 0 && !dec.stderr.trim(), dec.stderr.trim() ? dec.stderr.slice(0, 200) : '无解码错误');
// 2) 首/中/尾帧
for (const [n, t] of [['首帧', 0.05], ['中帧', job.project.duration / 2], ['尾帧', job.project.duration - 0.1]]) {
  const f = path.join(OUT, `${n}_${t.toFixed(2)}s.png`);
  ff(['-y', '-v', 'error', '-ss', String(t), '-i', mp4, '-frames:v', '1', f]);
  add(n, fs.existsSync(f), path.basename(f));
}

const browser = await chromium.launch({ executablePath: chromium.executablePath(), headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'] });
// 3) 浏览器实际播放
{
  const page = await browser.newPage();
  const url = '/output/' + job.output.split('/').map(encodeURIComponent).join('/');
  await page.goto(BASE + '/api/bootstrap'); // 同源页面（避免 about:blank 跨源与预加载策略）
  const r = await page.evaluate(async (src) => {
    document.body.innerHTML = `<video id="v" src="${src}" muted playsinline preload="auto" style="width:270px"></video>`;
    const v = document.getElementById('v'); v.load();
    await new Promise((res, rej) => { v.onloadeddata = res; v.onerror = () => rej(new Error('video error ' + (v.error && v.error.code))); setTimeout(() => rej(new Error('timeout')), 15000); });
    await v.play(); const t0 = v.currentTime; await new Promise((r) => setTimeout(r, 2000));
    const t1 = v.currentTime; v.currentTime = v.duration - 0.5; await new Promise((r) => setTimeout(r, 800));
    return { w: v.videoWidth, h: v.videoHeight, dur: v.duration, advanced: +(t1 - t0).toFixed(2), err: v.error ? v.error.code : null, ended: v.ended };
  }, url).catch((e) => ({ error: String(e) }));
  add('浏览器播放', !r.error && r.advanced > 1.2 && !r.err, JSON.stringify(r));
  await page.close();
}
// 4) 预览 = 导出：编辑器在同一工程、同一时刻（关字幕层）截图，与导出时的三维镜头片段同帧逐像素比较
{
  const proj = job.project;
  const cams = proj.tracks.find((t) => t.type === 'camera').clips.slice().sort((a, b) => a.start - b.start);
  const times = (process.env.TIMES || '2.0,13.5,20.5,25.0').split(',').map(Number);
  const page = await browser.newPage({ viewport: { width: 1700, height: 1300 }, deviceScaleFactor: 1 });
  await page.addInitScript((id) => localStorage.setItem('cks:lastProject', id), proj.id);
  await page.goto(BASE + '/');
  await page.waitForFunction(() => window.__studio?.getState().engine.stage === '就绪', null, { timeout: 120000 });
  await page.evaluate((q) => window.__studio.setState({ showSafe: false, showOverlay: false, quality: q }), job.settings.quality);
  await page.waitForTimeout(1500);
  for (const t of times) {
    const i = cams.findIndex((c, k) => t >= (k === 0 ? 0 : c.start) && (k === cams.length - 1 || t < cams[k + 1].start));
    const key = job.platePlan[i].key; const startF = i === 0 ? 0 : Math.round(cams[i].start * job.settings.fps);
    const plate = path.join(ROOT, 'cache/plates', key + '.mp4');
    const fi = Math.round(t * job.settings.fps) - startF;
    const a = path.join(OUT, `一致性_导出镜头_${t}s.png`), b = path.join(OUT, `一致性_编辑器预览_${t}s.png`);
    const tt = (fi + 0.5) / job.settings.fps; // 片段内精确时刻（帧中心）
    ff(['-y', '-v', 'error', '-i', plate, '-ss', tt.toFixed(4), '-vf', 'scale=540:960', '-frames:v', '1', a]);
    await page.evaluate((x) => window.__studio.setState({ t: x }), t); await page.waitForTimeout(900);
    const raw = path.join(OUT, `_raw_${t}.png`); await page.locator('.frame').screenshot({ path: raw });
    ff(['-y', '-v', 'error', '-i', raw, '-vf', 'scale=540:960', b]); fs.unlinkSync(raw);
    const val = psnrOf(rgb(['-i', a]), rgb(['-i', b]));
    add(`预览=导出 ${t}s`, val >= 26, `PSNR ${val.toFixed(1)} dB（镜头 ${i + 1}，第 ${fi} 帧；编辑器截图与导出镜头均缩到 540×960 比较）`);
  }
  await page.close();
}
// 5) 场景选择 / 参数保存后重开保留（临时测试工程，测完归档）
{
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  await page.goto(BASE + '/');
  await page.waitForFunction(() => window.__studio?.getState().engine.stage === '就绪', null, { timeout: 120000 });
  await page.click('button:has-text("新建工程")');
  await page.selectOption('.modal label:has-text("模板") select', 'scene-ad');
  await page.click('.modal footer button.primary');
  await page.waitForTimeout(1500);
  const pid = await page.evaluate(() => window.__studio.getState().project.id);
  await page.click('.panel.left .tabs button:has-text("场景")');
  await page.locator('.scene-cards li:has-text("公寓生活阳台")').click();
  await page.waitForTimeout(400);
  await page.locator('label.check:has-text("绿植") input').uncheck();
  await page.locator('label:has-text("机位方位偏移") input').fill('12');
  await page.waitForTimeout(2600); // 自动保存 1.5s
  await page.reload();
  await page.waitForFunction(() => window.__studio?.getState().engine.stage === '就绪', null, { timeout: 120000 });
  const st = await page.evaluate(() => { const p = window.__studio.getState().project; return { id: p.id, sceneId: p.sceneId, params: p.sceneParams }; });
  add('场景保存后重开保留', st.id === pid && st.sceneId === 'room-b' && st.params?.plant === false && st.params?.camYaw === 12, JSON.stringify(st));
  await page.click('.panel.left .tabs button:has-text("场景")');
  const cardOn = await page.locator('.scene-cards li.on').innerText();
  add('场景卡片选中态', cardOn.includes('公寓生活阳台'), cardOn.split('\n')[0]);
  await page.screenshot({ path: path.join(OUT, '工作台_场景库面板.png') });
  await fetch(`${BASE}/api/projects/${pid}/archive`, { method: 'POST' });
  await page.close();
}
await browser.close();
fs.writeFileSync(path.join(OUT, '验收结果.json'), JSON.stringify(R, null, 1));
process.exit(R.checks.every((c) => c.ok) ? 0 : 1);
