// 把 viewer.html 的运行演示逐帧录成 MP4（无头 Chrome 截图 → ffmpeg 编码）
// 用法：PUPPETEER_CORE=<puppeteer-core 目录> node record_demo.mjs <页面 URL> <输出 mp4> <ffmpeg 路径> [fps] [只录前 N 秒]
import { createRequire } from "module";
import { spawn } from "child_process";
const require = createRequire(import.meta.url);
const puppeteer = require(process.env.PUPPETEER_CORE);
const [url, out, ffmpeg, fpsArg, limitArg] = process.argv.slice(2);
const fps = Number(fpsArg || 30), limit = limitArg ? Number(limitArg) : null;

const browser = await puppeteer.launch({
  executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  headless: true,
  args: ["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist", "--hide-scrollbars", "--force-color-profile=srgb"],
  defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: 1 },
});
const page = await browser.newPage();
page.on("pageerror", e => console.error("页面错误：", e.message));
await page.goto(url, { waitUntil: "networkidle0" });
await page.waitForFunction("window.__ready === true && typeof window.__frame === 'function'", { timeout: 60000 });
await page.evaluate(() => document.fonts.ready);
const length = await page.evaluate("window.__videoLength");
const total = Math.ceil((limit ?? length) * fps);
console.log(`时长 ${length.toFixed(1)} s，录 ${total} 帧 @ ${fps} fps`);

const ff = spawn(ffmpeg, ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(fps), "-c:v", "mjpeg", "-i", "-",
  // 截图是全范围 JPEG：转成标准范围 BT.709，避免播放器发灰
  "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
  "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
  "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-movflags", "+faststart", out], { stdio: ["pipe", "inherit", "inherit"] });
const write = buf => new Promise((res, rej) => ff.stdin.write(buf, err => err ? rej(err) : res()));

const t0 = Date.now();
for (let i = 0; i < total; i++) {
  await page.evaluate(dt => window.__frame(dt), 1 / fps);
  await write(await page.screenshot({ type: "jpeg", quality: 93, optimizeForSpeed: true }));
  if (i % 150 === 0) console.log(`帧 ${i}/${total}，已用 ${((Date.now() - t0) / 1000).toFixed(0)} s`);
}
ff.stdin.end();
await new Promise(res => ff.on("close", res));
await browser.close();
console.log("完成：", out, `用时 ${((Date.now() - t0) / 1000).toFixed(0)} s`);
