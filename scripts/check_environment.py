#!/usr/bin/env python3
"""
Video Expert Analyzer v2.1 环境检测和依赖安装脚本
检测所有必要和可选依赖
"""

import subprocess
import sys
import shutil
import logging

logger = logging.getLogger(__name__)

def check_command(cmd: str, version_arg: str = "--version") -> tuple:
    """检查命令行工具是否可用"""
    try:
        result = subprocess.run(
            [cmd, version_arg],
            capture_output=True,
            text=True,
            timeout=10
        )
        version = result.stdout.strip() or result.stderr.strip()
        return True, version.split('\n')[0]
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False, ""

def check_python_package(package: str) -> bool:
    """检查 Python 包是否已安装"""
    try:
        __import__(package)
        return True
    except ImportError:
        return False

def main():
    logger.info("=" * 55)
    logger.info("🔍 Video Expert Analyzer v2.1 环境检测")
    logger.info("=" * 55)
    print()

    all_ok = True
    missing_cmds = []
    missing_pips = []

    # ── 1. 系统工具 ──
    logger.info("1️⃣  系统工具")

    # 检查 FFmpeg
    ok, version = check_command("ffmpeg", "-version")
    if ok:
        logger.info(f"   ✅ ffmpeg: {version[:60]}")
    else:
        logger.error(f"   ❌ ffmpeg 未安装 → brew install ffmpeg / 下载 FFmpeg")
        all_ok = False

    # 检查 yt-dlp (支持多种调用方式)
    ok, version = False, ""

    # 方法1: 直接命令
    try:
        result = subprocess.run(["yt-dlp", "--version"], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            ok, version = True, result.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    except Exception as e:
        logger.warning(f"   ⚠️  yt-dlp 检测异常: {e}")

    # 方法2: 通过 py -m 调用
    if not ok:
        try:
            result = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                ok, version = True, result.stdout.strip()
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        except Exception as e:
            logger.warning(f"   ⚠️  yt-dlp (module) 检测异常: {e}")

    if ok:
        logger.info(f"   ✅ yt-dlp: {version}")
    else:
        logger.error(f"   ❌ yt-dlp 未安装 → pip3 install yt-dlp")
        all_ok = False

    # ── 2. 核心 Python 依赖（必需） ──
    logger.info("\n2️⃣  核心 Python 依赖（必需）")

    core_packages = {
        "scenedetect": "scenedetect[opencv]",
        "requests": "requests",
        "torch": "torch",
    }

    for import_name, pip_name in core_packages.items():
        if check_python_package(import_name):
            logger.info(f"   ✅ {pip_name}")
        else:
            logger.error(f"   ❌ {pip_name} 未安装")
            missing_pips.append(pip_name)
            all_ok = False

    # ── 3. 语音转录依赖（FunASR） ──
    logger.info("\n3️⃣  语音转录 (FunASR)")

    funasr_packages = {
        "funasr": "funasr",
        "modelscope": "modelscope",
        "torchaudio": "torchaudio",
    }

    for import_name, pip_name in funasr_packages.items():
        if check_python_package(import_name):
            logger.info(f"   ✅ {pip_name}")
        else:
            logger.error(f"   ❌ {pip_name} 未安装")
            missing_pips.append(pip_name)
            all_ok = False

    # ── 4. 可选依赖 ──
    logger.info("\n4️⃣  可选依赖")

    optional = {
        "openai": ("openai", "API 模式评分"),
        "rapidocr_onnxruntime": ("rapidocr-onnxruntime", "烧录字幕 OCR 检测"),
    }

    for import_name, (pip_name, desc) in optional.items():
        if check_python_package(import_name):
            logger.info(f"   ✅ {pip_name} ({desc})")
        else:
            logger.warning(f"   ⚠️  {pip_name} 未安装 ({desc}) → pip3 install {pip_name}")

    # ── 5. CUDA / MPS 检测 ──
    logger.info("\n5️⃣  GPU 加速")
    try:
        import torch
        if torch.cuda.is_available():
            logger.info(f"   ✅ CUDA: {torch.cuda.get_device_name(0)}")
        elif hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
            logger.info(f"   ✅ Apple MPS (Metal) 可用")
        else:
            logger.warning("   ⚠️  无 GPU 加速，将使用 CPU（FunASR 转录可能较慢）")
    except ImportError:
        logger.warning("   ⚠️  PyTorch 未安装，无法检测 GPU")

    # ── 结果汇总 ──
    print()
    logger.info("=" * 55)

    if all_ok:
        logger.info("✅ 所有核心依赖已满足！可以开始使用 Video Expert Analyzer。")
        print()
        logger.info("快速开始：")
        logger.info("  python3 scripts/pipeline_enhanced.py --setup")
        logger.info("  python3 scripts/pipeline_enhanced.py <视频URL>")
    else:
        logger.error("❌ 存在缺失依赖，请执行以下命令安装：")
        print()
        if missing_pips:
            logger.info(f"  pip3 install {' '.join(missing_pips)}")
        for cmd in missing_cmds:
            logger.info(f"  {cmd}")
        print()
        logger.info("或一键安装所有依赖：")
        logger.info("  pip3 install -r requirements.txt")

    logger.info("=" * 55)
    return 0 if all_ok else 1

if __name__ == "__main__":
    sys.exit(main())
