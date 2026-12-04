@echo off
REM FLASH-Expert 上游镜像一键刷新（双击执行）
REM ==================================================
REM 默认：从 GitHub 浅克隆最新版到 skills/flash-knowledge/upstream/FLASH-Expert
REM 参数：
REM   --from-local   保留本地镜像，只更新 manifest / SKILL.md 锚点
REM   --status       查看远端 HEAD 与本地 manifest commit
REM   --dry-run      仅展示计划，不落盘
REM   --remote URL   覆盖远端地址
REM   --branch NAME  覆盖分支（默认 main）

cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

python pull_flash_expert.py %*

echo.
pause
