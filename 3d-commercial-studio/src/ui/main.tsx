import { createRoot } from 'react-dom/client';
import { App } from './App';
import { useStudio } from './store';
import './styles.css';

// 字体：兰亭黑（主图工程拆出的系统字体，仅本地渲染）——面板丝印与字幕共用
for (const [n, u] of [['LTH-Demi', '/fonts/LantingheiSC-Demibold.ttf'], ['LTH-Heavy', '/fonts/LantingheiSC-Heavy.ttf']]) {
  new FontFace(n, `url(${u})`).load().then((f) => document.fonts.add(f)).catch(() => undefined);
}

if (import.meta.env.DEV) (window as any).__studio = useStudio; // 仅开发模式：便于自动化测试检查状态

createRoot(document.getElementById('root')!).render(<App />);
