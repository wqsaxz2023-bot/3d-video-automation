"""把长时间任务完全脱离当前会话 / 应用进程树运行（double fork + setsid，父进程变为 launchd）。
应用退出或会话结束时，nohup 启动的子进程仍会被一并终止（10-21 实测），所以长渲染、服务器都用本脚本启动。
用法：python3 tools/detach.py <日志文件> <命令> [参数...]   （工作目录 = 当前目录；打印最终进程号）
"""
import os, sys
log, cmd = sys.argv[1], sys.argv[2:]
r, w = os.pipe()
if os.fork() > 0:
    os.close(w); print(os.read(r, 64).decode().strip()); sys.exit(0)
os.close(r); os.setsid()
if os.fork() > 0: os._exit(0)
fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
os.dup2(fd, 1); os.dup2(fd, 2); os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
os.write(w, str(os.getpid()).encode()); os.close(w)
os.execvp(cmd[0], cmd)
