#!/usr/bin/env python3
"""
T-990 全片 20 段（SEQ_01–SEQ_17）火山方舟 Doubao-Seed-Audio-1.5 免费60分钟额度
纯正标准普通话声纹锁定 ADR 配音 + 硬字幕 + -16 LUFS 全片合成管线
"""
import base64
import concurrent.futures
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

ARK_URL = "https://ark.cn-beijing.volces.com/api/v3/contents/generations"
ARK_KEY = os.environ.get("VOLC_API_KEY", "")
MODEL = "doubao-seed-audio-1-5-261128"

BASE = Path("$HOME/Documents/T990_Flow_Rebuild_v2")
CLIPS_DIR = BASE / "clips"
ADR_DIR = BASE / "volc_adr"
DUB_DIR = BASE / "clips_dubbed"
ADR_DIR.mkdir(parents=True, exist_ok=True)
DUB_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG = "/Applications/ChatCut.app/Contents/Resources/app.asar.unpacked/node_modules/ffmpeg-ffprobe-static/ffmpeg"
FFPROBE = "/Applications/ChatCut.app/Contents/Resources/app.asar.unpacked/node_modules/ffmpeg-ffprobe-static/ffprobe"
FONT = "/System/Library/Fonts/STHeiti Medium.ttc"

ROLE_ANCHOR_PROMPTS = {
    "boss": "请用纯正标准普通话女高管声音朗读：我们这款儿童绿色玩具拖拉机，主打孩子真实手动驾驶。",
    "director": "请用纯正标准普通话青年男导演声音，充满朝气清晰朗读：领导，那拍摄预算呢？报告领导，我有个故事板比喻想法！",
    "girl": "请用纯正标准普通话年轻女策划声音，清脆灵动清晰朗读：拉到荒野沙石大片场，按百亿工程纪录片的排面实拍卸积木怎么样？",
    "narrator": "请用纯正标准普通话资深男纪录片播音员声音，浑厚沉稳清晰朗读：后勤团队正在为小驾驶员整理背带裤、装载积木，省力，只给下一代。",
}

# Full 20-clip timeline matching actual generated video pacing (SEQ_01..SEQ_17)
SCRIPT = {
    "SEQ_01": {
        "lines": [
            {"role": "boss", "tone": "从容自信、自然干练", "text": "我们这款儿童绿色玩具拖拉机，主打孩子真实手动驾驶。", "start": 0.12, "end": 3.75},
            {"role": "boss", "tone": "自然干脆承接", "text": "这是实拍样车。", "start": 3.95, "end": 5.75},
        ],
    },
    "SEQ_02": {
        "lines": [
            {"role": "boss", "tone": "平稳清晰解说", "text": "这是我们的日常演示视频。", "start": 0.15, "end": 2.35},
            {"role": "boss", "tone": "明快清晰", "text": "手扶方向盘转向，大花纹塑料轮，", "start": 2.50, "end": 5.10},
            {"role": "boss", "tone": "重音明确", "text": "停稳后大人手动向车尾翻斗卸货，", "start": 5.30, "end": 8.20},
            {"role": "boss", "tone": "自信收尾", "text": "这些基础玩法就不多说了，都是实打实的结构。", "start": 8.35, "end": 11.75},
        ],
    },
    "SEQ_03": {
        "lines": [
            {"role": "boss", "tone": "干练布置任务", "text": "这次想找你们拍支大片级宣传片。", "start": 0.10, "end": 2.40},
            {"role": "director", "tone": "两眼放光期待试探", "text": "领导，那拍摄预算呢？", "start": 2.55, "end": 4.40},
            {"role": "boss", "tone": "豪横自信略带调侃", "text": "没有上限！别让贫穷限制了你们的拍摄排面！", "start": 4.55, "end": 7.65},
            {"role": "director", "tone": "激动兴奋高声汇报", "text": "报告领导！我有个故事板比喻想法！", "start": 7.80, "end": 10.80},
        ],
    },
    "SEQ_04": {
        "badge": "导演提案脑洞画面 · 非产品实际功能",
        "lines": [
            {"role": "director", "tone": "兴奋起范儿解说", "text": "开场咱们先用脑洞比喻，假想它能自动出门遛娃！", "start": 0.15, "end": 3.55},
            {"role": "director", "tone": "轻快反差", "text": "画面切回家里，爸妈都在睡觉，反差一下就出来了！", "start": 3.70, "end": 6.45},
            {"role": "director", "tone": "昂扬夸张", "text": "遇到台阶，就比喻成越野底盘加空气悬挂，也能轻松跨越！", "start": 6.60, "end": 9.85},
        ],
    },
    "SEQ_05": {
        "badge": "导演提案脑洞画面 · 非产品实际功能",
        "lines": [
            {"role": "director", "tone": "神秘紧张转高能", "text": "再比喻检测到周围有坏人，Sport模式瞬间启动！", "start": 0.15, "end": 3.85},
            {"role": "director", "tone": "得意拉满节奏", "text": "一脚油门直接甩开，宝宝稳稳当当看风景！", "start": 4.20, "end": 9.60},
        ],
    },
    "SEQ_06": {
        "lines": [
            {"role": "boss", "tone": "果断抬手打断", "text": "我打断一下啊！你们这脑洞还是没有——", "start": 0.10, "end": 2.45},
            {"role": "boss", "tone": "严肃认真点拨", "text": "跳出传统童车的思路！", "start": 2.65, "end": 4.85},
            {"role": "boss", "tone": "诗意憧憬宏大", "text": "我们要做的事，是重新定义小小农机手的出行气魄！想象一下——", "start": 5.10, "end": 9.80},
        ],
    },
    "SEQ_07": {
        "badge": "品牌精神概念画面 · 非产品实际功能",
        "lines": [
            {"role": "boss", "tone": "温柔向往大气", "text": "想象它穿过茂密的丛林，", "start": 0.15, "end": 2.25},
            {"role": "boss", "tone": "层层递进", "text": "越过峡谷，直上雪线！", "start": 2.40, "end": 4.65},
            {"role": "boss", "tone": "史诗拉远感叹", "text": "最后镜头拉远——小拖拉机载着宝宝驶上最高雪峰之巅！", "start": 5.00, "end": 9.75},
        ],
    },
    "SEQ_08": {
        "lines": [
            {"role": "director", "tone": "哭笑不得质疑吐槽", "text": "玩具拖拉机爬雪峰？领导，这会不会有点太扯了？", "start": 0.15, "end": 3.15},
            {"role": "boss", "tone": "失笑摆手轻松解释", "text": "我只是给你们举个例子，帮你们理解一下品牌精神！", "start": 3.35, "end": 6.65},
            {"role": "boss", "tone": "收笑转认真", "text": "另外，车身厚实安全，也是我们重点想体现的。", "start": 6.80, "end": 9.85},
        ],
    },
    "SEQ_09": {
        "lines": [
            {"role": "director", "tone": "胸有成竹自信接话", "text": "这点我早就想好了！", "start": 0.15, "end": 2.15},
            {"role": "director", "tone": "语速明快有说服力", "text": "安全这东西光靠嘴说观众会觉得假，", "start": 2.30, "end": 5.50},
            {"role": "director", "tone": "神秘兴奋抛出点子", "text": "我建议片头先来段重卡对峙的悬念比喻大片！", "start": 5.65, "end": 9.75},
        ],
    },
    "SEQ_10A": {
        "badge": "导演提案悬念比喻 · 非实拍测试",
        "lines": [
            {"role": "director", "tone": "高燃夸张安利", "text": "拖拉机和重卡模型影棚对峙，网上的话题热度绝对拉满！", "start": 0.15, "end": 4.60},
            {"role": "director", "tone": "紧凑专业剪辑腔", "text": "两车正面对冲，多机位高速摄影推拉对比！", "start": 4.80, "end": 9.75},
        ],
    },
    "SEQ_10B": {
        "badge": "导演提案悬念比喻 · 非实拍测试",
        "lines": [
            {"role": "director", "tone": "紧张悬疑推进", "text": "交叉剪辑，一秒的对峙片段，咱们给它剪成十秒！", "start": 0.15, "end": 4.60},
            {"role": "director", "tone": "突然急停重音", "text": "就在马上要碰上的前一刻——直接cut！真相放到下集揭晓！", "start": 4.80, "end": 9.80},
        ],
    },
    "SEQ_11": {
        "lines": [
            {"role": "director", "tone": "得意扬眉等夸奖", "text": "怎么样，这悬念拉满吧？", "start": 0.15, "end": 2.15},
            {"role": "director", "tone": "心虚小心翼翼试探", "text": "领导，是有哪不合适吗？", "start": 4.10, "end": 6.15},
            {"role": "boss", "tone": "忍俊不禁摇头笑侃", "text": "拿儿童慢速玩具车和半挂对峙？亏你们能想得出来！", "start": 6.30, "end": 9.85},
        ],
    },
    "SEQ_12A": {
        "badge": "虚构童话比喻 · 非产品实际功能",
        "lines": [
            {"role": "boss", "tone": "一本正经反整活", "text": "真要加虚构脑洞，也得温馨点——比如假想个童话守护伞！", "start": 0.15, "end": 4.05},
            {"role": "boss", "tone": "轻柔生动描绘", "text": "遇到小皮球滚过来时，童话魔法让小座椅轻轻飘起！", "start": 4.25, "end": 9.75},
        ],
    },
    "SEQ_12B": {
        "badge": "虚构童话比喻 · 非产品实际功能",
        "lines": [
            {"role": "boss", "tone": "温馨欢快收束", "text": "在空中打开大降落伞，稳稳落回花丛里，这才叫童话比喻嘛！", "start": 0.15, "end": 5.50},
            {"role": "boss", "tone": "微笑自信点头", "text": "是不是既梦幻又安全？", "start": 6.00, "end": 9.30},
        ],
    },
    "SEQ_13": {
        "lines": [
            {"role": "director", "tone": "夸张竖大拇指捧哏", "text": "连虚构比喻都这么人性化！", "start": 0.10, "end": 2.25},
            {"role": "boss", "tone": "傲娇一笑转回实拍", "text": "那当然！不过比喻归比喻，正片必须全部实拍真车真实动作！", "start": 2.40, "end": 5.80},
            {"role": "boss", "tone": "热情生动讲解", "text": "我们专门为宝爸设计了车尾手动后翻大拖斗，让娃自己开过来停稳，宝爸亲手翻斗卸货过把瘾！", "start": 5.95, "end": 9.85},
        ],
    },
    "SEQ_14A": {
        "lines": [
            {"role": "director", "tone": "兴奋竖手指提议", "text": "这个好！那咱们去小区塑胶道搞个亲子运积木实拍！", "start": 0.15, "end": 3.75},
            {"role": "boss", "tone": "嫌弃果断摇头否定", "text": "不行！现在是个童车就在小区塑胶道拍，太low了！", "start": 3.90, "end": 7.80},
        ],
    },
    "SEQ_14B": {
        "lines": [
            {"role": "girl", "tone": "双眼放光清脆抢答", "text": "拉到荒野沙石大片场，按百亿工程纪录片的排面实拍卸积木怎么样？", "start": 0.10, "end": 3.65},
            {"role": "boss", "tone": "被喷水惊住后大喜拍板", "text": "这个好！", "start": 7.35, "end": 9.50},
        ],
    },
    "SEQ_15": {
        "lines": [
            {"role": "narrator", "tone": "庄重专业F1赛事解说腔", "text": "后勤团队正在为小驾驶员整理背带裤、装载积木，", "start": 0.15, "end": 3.70},
            {"role": "narrator", "tone": "沉稳蓄势仪式感", "text": "手动卸货任务进入最后准备阶段！", "start": 3.90, "end": 6.60},
        ],
    },
    "SEQ_16": {
        "lines": [
            {"role": "narrator", "tone": "浑厚激昂纪录片旁白", "text": "十机位航拍到位，小小农机手稳稳驶向终点线！", "start": 0.50, "end": 5.20},
            {"role": "boss", "tone": "戴耳麦激动挥拳高呼", "text": "停稳了！宝爸上！", "start": 7.60, "end": 9.80},
        ],
    },
    "SEQ_17": {
        "lines": [
            {"role": "narrator", "tone": "高潮凝重转温和收尾", "text": "精准停稳，宝爸手动翻斗，一键省力倾卸。", "start": 0.30, "end": 4.50},
            {"role": "narrator", "tone": "沉稳经典广告标语落版", "text": "省力，只给下一代。", "start": 6.80, "end": 9.65},
        ],
    },
}


def call_ark_audio(prompt_text, ref_wav_path, out_wav):
    if out_wav.exists() and out_wav.stat().st_size > 4000:
        return
    content = []
    if ref_wav_path and ref_wav_path.exists():
        b64 = base64.b64encode(ref_wav_path.read_bytes()).decode()
        content.append({"type": "audio_url", "role": "reference_audio", "audio_url": {"url": f"data:audio/wav;base64,{b64}"}})
        content.append({"type": "text", "text": prompt_text})
    else:
        content.append({"type": "text", "text": prompt_text})

    payload = {"model": MODEL, "content": content}
    headers = {"Authorization": f"Bearer {ARK_KEY}", "Content-Type": "application/json"}
    req = urllib.request.Request(ARK_URL, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.loads(r.read().decode())
    audio_url = res["content"]["audios"][0]["url"]
    with urllib.request.urlopen(audio_url, timeout=30) as ar:
        raw_wav = out_wav.with_name(out_wav.stem + "_raw.wav")
        raw_wav.write_bytes(ar.read())
    subprocess.check_call([
        FFMPEG, "-y", "-i", str(raw_wav),
        "-af", "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB,areverse",
        "-ar", "48000", "-ac", "2", str(out_wav), "-loglevel", "error"
    ])


def get_dur(path):
    return float(subprocess.check_output([
        FFPROBE, "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ], text=True).strip())


def ensure_anchors():
    anchors = {}
    for role, prompt in ROLE_ANCHOR_PROMPTS.items():
        p = ADR_DIR / f"anchor_{role}.wav"
        if role == "boss" and Path("/tmp/t990-reference/ark_seed_test.wav").exists() and not p.exists():
            subprocess.check_call([
                FFMPEG, "-y", "-i", "/tmp/t990-reference/ark_seed_test.wav",
                "-af", "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-42dB,areverse",
                "-ar", "48000", "-ac", "2", str(p), "-loglevel", "error"
            ])
        call_ark_audio(prompt, None, p)
        anchors[role] = p
        print(f"[Anchor OK] {role} -> {p}")
    return anchors


def fit_and_place(in_wav, out_wav, start_s, end_s):
    dur = get_dur(in_wav)
    avail = max(end_s - start_s - 0.05, 0.5)
    filters = []
    if dur > avail:
        req = dur / avail
        while req > 2.0:
            filters.append("atempo=2.0")
            req /= 2.0
        filters.append(f"atempo={req:.4f}")
    delay_ms = int(round(start_s * 1000))
    filters.append(f"adelay={delay_ms}|{delay_ms}")
    subprocess.check_call([
        FFMPEG, "-y", "-i", str(in_wav), "-af", ",".join(filters),
        "-ar", "48000", "-ac", "2", str(out_wav), "-loglevel", "error"
    ])


def process_clip(seq_id, cfg, anchors):
    in_mp4 = CLIPS_DIR / f"{seq_id}.mp4"
    out_clean = DUB_DIR / f"{seq_id}_clean.mp4"
    out_sub = DUB_DIR / f"{seq_id}_sub.mp4"
    vid_dur = get_dur(in_mp4)

    placed = []
    for idx, ln in enumerate(cfg["lines"]):
        wav_raw = ADR_DIR / f"{seq_id}_L{idx+1}.wav"
        wav_placed = ADR_DIR / f"{seq_id}_L{idx+1}_placed.wav"
        prompt = f"严格保持参考音频中同一说话人的音色与纯正标准普通话口音，用{ln['tone']}的语气直接朗读以下台词（不要加任何额外字词或旁白）：{ln['text']}"
        call_ark_audio(prompt, anchors[ln["role"]], wav_raw)
        fit_and_place(wav_raw, wav_placed, ln["start"], ln["end"])
        placed.append((wav_placed, ln["start"], ln["end"], ln["text"]))

    bed_wav = ADR_DIR / f"{seq_id}_bed.wav"
    subprocess.check_call([
        FFMPEG, "-y", "-f", "lavfi", "-i", f"anoisesrc=color=pink:r=48000:a=0.005:d={vid_dur:.3f}",
        "-af", "lowpass=f=850,highpass=f=90", "-ac", "2", str(bed_wav), "-loglevel", "error"
    ])

    inputs = ["-i", str(bed_wav)]
    for pw, _, _, _ in placed:
        inputs.extend(["-i", str(pw)])
    n_in = 1 + len(placed)
    mix_f = "".join(f"[{i}:a]" for i in range(n_in)) + f"amix=inputs={n_in}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
    mixed = ADR_DIR / f"{seq_id}_mixed.wav"
    subprocess.check_call([FFMPEG, "-y", *inputs, "-filter_complex", mix_f, "-map", "[aout]", str(mixed), "-loglevel", "error"])

    subprocess.check_call([
        FFMPEG, "-y", "-i", str(in_mp4), "-i", str(mixed),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(out_clean), "-loglevel", "error"
    ])

    # Burn crisp Chinese subtitles + optional creative-concept corner badge
    vf = []
    if cfg.get("badge"):
        btxt = cfg["badge"].replace("'", "\\'")
        vf.append(f"drawtext=fontfile='{FONT}':text='{btxt}':fontsize=20:fontcolor=white@0.88:box=1:boxcolor=black@0.45:boxborderw=6:x=w-text_w-24:y=36")
    for _, s, e, txt in placed:
        clean_t = txt.replace("'", "\\'").replace("：", " ").replace("，", " ").replace("。", "").replace("！", "").replace("？", "").replace("——", " ")
        # Split long lines (>16 chars) into 2 lines for 9:16 readability
        if len(clean_t) > 16:
            mid = len(clean_t) // 2
            sp = clean_t.find(" ", mid - 3)
            if sp != -1 and sp < len(clean_t) - 2:
                clean_t = clean_t[:sp] + "\n" + clean_t[sp + 1:]
        vf.append(f"drawtext=fontfile='{FONT}':text='{clean_t}':fontsize=34:fontcolor=white:borderw=3:bordercolor=black@0.85:x=(w-text_w)/2:y=h-180:enable='between(t,{s:.2f},{e:.2f})'")

    if vf:
        subprocess.check_call([
            FFMPEG, "-y", "-i", str(out_clean), "-vf", ",".join(vf),
            "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-c:a", "copy",
            str(out_sub), "-loglevel", "error"
        ])
    else:
        subprocess.check_call(["cp", str(out_clean), str(out_sub)])

    print(f"[Clip Ready] {seq_id}")
    return seq_id


def main():
    anchors = ensure_anchors()
    order = [
        "SEQ_01", "SEQ_02", "SEQ_03", "SEQ_04", "SEQ_05", "SEQ_06", "SEQ_07",
        "SEQ_08", "SEQ_09", "SEQ_10A", "SEQ_10B", "SEQ_11", "SEQ_12A", "SEQ_12B",
        "SEQ_13", "SEQ_14A", "SEQ_14B", "SEQ_15", "SEQ_16", "SEQ_17"
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(lambda sid: process_clip(sid, SCRIPT[sid], anchors), order))

    for suffix, out_name in [("clean", "T990_Full_Master_VolcCN_Clean.mp4"), ("sub", "T990_Full_Master_VolcCN_Subtitled.mp4")]:
        lst = DUB_DIR / f"concat_{suffix}.txt"
        lst.write_text("\n".join(f"file '{DUB_DIR / f'{sid}_{suffix}.mp4'}'" for sid in order) + "\n", encoding="utf-8")
        out_mp4 = BASE / out_name
        subprocess.check_call([
            FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
            "-c:v", "libx264", "-crf", "18", "-preset", "fast",
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            str(out_mp4), "-loglevel", "error"
        ])
        print(f"[MASTER EXPORTED] {out_mp4}")


if __name__ == "__main__":
    main()
