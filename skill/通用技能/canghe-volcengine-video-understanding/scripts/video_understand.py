#!/usr/bin/env python3
"""
火山視頻理解工具
使用火山方舟視頻理解 API 分析視頻內容
"""

import os
import sys
import json
import time
import argparse
import requests
from pathlib import Path
from typing import Optional

# 添加 common 模塊到路徑
COMMON_DIR = Path(__file__).parent.parent.parent / "common"
sys.path.insert(0, str(COMMON_DIR))

# 導入環境變量工具
try:
    from env_utils import load_env, require_env_key
except ImportError:
    print("錯誤: 無法加載 env_utils 模塊", file=sys.stderr)
    sys.exit(1)

# 加載環境變量
load_env()

# API 配置
API_KEY = None  # 將通過 get_api_key() 獲取
BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_MODEL = "doubao-seed-2-0-pro-260215"
DEFAULT_FPS = 1


def get_api_key():
    """獲取 API Key"""
    return require_env_key("ARK_API_KEY")


def upload_video_file(api_key: str, file_path: str, fps: int = 1) -> str:
    """
    使用 Files API 上傳視頻文件，支持預處理配置
    
    Args:
        api_key: API 密鑰
        file_path: 本地視頻文件路徑
        fps: 視頻採樣幀率（默認 1）
    
    Returns:
        file_id: 上傳後的文件 ID
    """
    headers = {
        "Authorization": f"Bearer {api_key}"
    }
    
    try:
        # 使用 requests 的 multipart 上傳，包含預處理配置
        with open(file_path, "rb") as f:
            files = {
                "file": (os.path.basename(file_path), f, "video/mp4"),
                "purpose": (None, "user_data")
            }
            
            # 添加預處理配置 - FPS
            data = {
                "preprocess_configs[video][fps]": str(fps)
            }
            
            response = requests.post(
                f"{BASE_URL}/files",
                headers=headers,
                files=files,
                data=data,
                timeout=120
            )
            
            print(f"上傳響應狀態: {response.status_code}")
            
            if response.status_code != 200:
                print(f"響應內容: {response.text[:500]}")
            
            response.raise_for_status()
            result = response.json()
            
            if result.get("id"):
                return result["id"]
            else:
                raise Exception(f"上傳失敗: {result}")
    except Exception as e:
        raise Exception(f"上傳文件失敗: {e}")


def create_video_understanding_task(
    api_key: str,
    model: str,
    file_id: str,
    instruction: str,
    fps: int = 1
) -> dict:
    """
    創建視頻理解任務 - 使用 Responses API 和 Files API file_id
    
    Args:
        api_key: API 密鑰
        model: 模型 ID
        file_id: Files API 上傳後的文件 ID
        instruction: 用戶指令/問題
        fps: 幀率（默認 1）
    
    Returns:
        任務創建結果
    """
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    
    # 使用 Responses API 格式，引用 file_id
    payload = {
        "model": model,
        "input": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_video",
                        "file_id": file_id
                    },
                    {
                        "type": "input_text",
                        "text": instruction
                    }
                ]
            }
        ]
    }
    
    try:
        print(f"使用 Responses API，文件 ID: {file_id}")
        response = requests.post(
            f"{BASE_URL}/responses",
            headers=headers,
            json=payload,
            timeout=300
        )
        
        if response.status_code != 200:
            print(f"錯誤響應: {response.text[:1000]}")
        
        response.raise_for_status()
        return response.json()
    except Exception as e:
        raise Exception(f"創建任務失敗: {e}")


def wait_for_file_processing(api_key: str, file_id: str, max_wait: int = 180) -> dict:
    """
    等待文件處理完成
    
    Args:
        api_key: API 密鑰
        file_id: 文件 ID
        max_wait: 最大等待時間（秒）
    
    Returns:
        文件信息
    """
    headers = {"Authorization": f"Bearer {api_key}"}
    start_time = time.time()
    
    print("⏳ 等待視頻預處理完成...")
    check_count = 0
    
    while time.time() - start_time < max_wait:
        response = requests.get(
            f"{BASE_URL}/files/{file_id}",
            headers=headers,
            timeout=30
        )
        result = response.json()
        
        status = result.get("status", "unknown")
        check_count += 1
        
        # 每10次檢查打印一次狀態
        if check_count % 10 == 0:
            print(f"   狀態: {status} ({int(time.time() - start_time)}s)...", end="\r", flush=True)
        
        # active 或 processed 狀態都可以使用
        if status in ["active", "processed"]:
            print(f"\n✅ 視頻預處理完成 (狀態: {status}, 耗時: {int(time.time() - start_time)}s)")
            return result
        elif status == "error":
            raise Exception(f"文件處理失敗: {result}")
        
        time.sleep(2)
    
    # 超時但如果是 active 狀態，也嘗試繼續
    print(f"\n⚠️  等待超時，但文件狀態為 {status}，嘗試繼續...")
    return result


def analyze_video(
    file_path: str,
    instruction: str,
    model: str = DEFAULT_MODEL,
    fps: int = DEFAULT_FPS,
    wait: bool = True
) -> dict:
    """
    分析視頻內容 - 使用 Files API 上傳（推薦方式）
    
    Args:
        file_path: 視頻文件路徑
        instruction: 用戶指令/問題
        model: 模型 ID
        fps: 幀率
        wait: 是否等待完成
    
    Returns:
        分析結果
    """
    api_key = get_api_key()
    
    # 檢查文件
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")
    
    file_size = os.path.getsize(file_path) / 1024 / 1024
    print(f"📁 視頻文件: {file_path}")
    print(f"📦 文件大小: {file_size:.1f} MB")
    print(f"🤖 使用模型: {model}")
    print(f"🎬 FPS: {fps}")
    print(f"📝 指令: {instruction}")
    print()
    
    # 步驟 1: 使用 Files API 上傳視頻
    print("☁️  使用 Files API 上傳視頻...")
    file_id = upload_video_file(api_key, file_path, fps)
    print(f"✅ 上傳成功，文件ID: {file_id}")
    print()
    
    # 步驟 2: 等待文件處理完成
    wait_for_file_processing(api_key, file_id)
    print()
    
    # 步驟 3: 創建理解任務
    print("🧠 分析視頻內容...")
    print("⏳ 這可能需要一些時間，請耐心等待...")
    print()
    
    result = create_video_understanding_task(
        api_key=api_key,
        model=model,
        file_id=file_id,
        instruction=instruction,
        fps=fps
    )
    
    return result


def main():
    parser = argparse.ArgumentParser(
        description="火山視頻理解 - 分析視頻內容",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 基礎分析
  python3 video_understand.py /path/to/video.mp4 "描述這個視頻的內容"
  
  # 指定模型和幀率
  python3 video_understand.py /path/to/video.mp4 "總結視頻要點" --model doubao-seed-2-0-pro-260215 --fps 2
  
  # 詳細分析
  python3 video_understand.py /path/to/video.mp4 "分析視頻中的人物情感和動作" --fps 1
        """
    )
    
    parser.add_argument("video_path", help="視頻文件路徑")
    parser.add_argument("instruction", help="分析指令/問題")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"模型ID (默認: {DEFAULT_MODEL})")
    parser.add_argument("--fps", type=int, default=DEFAULT_FPS, help=f"幀率 (默認: {DEFAULT_FPS})")
    parser.add_argument("--output", "-o", help="輸出結果到文件")
    
    args = parser.parse_args()
    
    try:
        # 執行分析
        result = analyze_video(
            file_path=args.video_path,
            instruction=args.instruction,
            model=args.model,
            fps=args.fps
        )
        
        # 格式化輸出
        print("\n" + "="*60)
        print("📊 分析結果")
        print("="*60)
        
        # 提取回答內容 - Responses API 格式
        content = ""
        if "output" in result:
            # Responses API 格式
            for item in result.get("output", []):
                if item.get("type") == "message":
                    for content_item in item.get("content", []):
                        if content_item.get("type") == "output_text":
                            content = content_item.get("text", "")
                            break
        elif "choices" in result and len(result["choices"]) > 0:
            # Chat API 格式（兼容）
            content = result["choices"][0].get("message", {}).get("content", "")
        
        if content:
            print(content)
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        
        # 保存到文件
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            print(f"\n💾 結果已保存: {args.output}")
        
        print("\n✅ 分析完成!")
        
    except Exception as e:
        print(f"\n❌ 錯誤: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
