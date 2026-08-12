#!/bin/bash
# 周刊自动部署：内容更新后推送到 GitHub Pages 仓库
# 用法：bash deploy_weekly.sh（从仓库任意位置运行）
# 仓库根 = 脚本所在目录的上级；内容在仓库根的 newsletter/ 子目录
cd "$(dirname "$0")/../newsletter" || { echo "newsletter 目录不存在"; exit 1; }
git add -A
if git diff --cached --quiet; then
    echo "无内容变更，跳过提交推送"
    exit 0
fi
git -c user.name="myjbjy" -c user.email="myjbjy@hdec.com" commit -m "📬 周刊自动更新 $(date +%F)" >/dev/null 2>&1
if git push origin main >/dev/null 2>&1; then
    echo "已推送到 GitHub Pages: https://myjbjy.github.io/github-trending-weekly/"
else
    echo "推送失败，请检查 git 凭据"; exit 1
fi
