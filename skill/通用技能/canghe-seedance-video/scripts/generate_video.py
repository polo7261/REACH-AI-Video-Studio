#!/usr/bin/env python3
"""
Seedance 視頻生成工具
使用 volcenginesdkarkruntime SDK 調用 Seedance API
"""

import os
import sys
import json
import time
import argparse
from typing import Optional, List, Dict
from pathlib import Path

# 添加 common 模塊到路徑
COMMON_DIR = Path(__file__).parent.parent.parent / "common"
sys.path.insert(0, str(COMMON_DIR))

# 導入環境變量工具
try:
    from env_utils import load_env, require_env_key
except ImportError:
    print("錯誤: 無法加載 env_utils 模塊", file=sys.stderr)
    sys.exit(1)

# 嘗試導入 SDK
try:
    from volcenginesdkarkruntime import Ark
    HAS_SDK = True
except ImportError:
    HAS_SDK = False
    print("錯誤: 請先安裝 SDK: pip install 'volcengine-python-sdk[ark]'")
    sys.exit(1)

# 加載環境變量
load_env()

# API 配置 - 無默認值，必須從環境變量獲取
API_KEY = require_env_key("ARK_API_KEY", ["SEEDANCE_API_KEY"])
BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"


def create_video_task(
    client: Ark,
    model: str,
    prompt: str,
    duration: int = 5,
    ratio: str = "16:9",
    watermark: bool = False,
    return_last_frame: bool = False,
    image_url: Optional[str] = None
) -> dict:
    """
    創建視頻生成任務
    
    Args:
        client: Ark 客戶端
        model: 模型 ID (如 doubao-seedance-1-5-pro-251215)
        prompt: 視頻描述提示詞
        duration: 視頻時長秒數 (默認 5秒)
        ratio: 寬高比 (默認 16:9)
        watermark: 是否添加水印
        return_last_frame: 是否返回最後一幀
        image_url: 首幀圖片 URL (圖生視頻時使用)
    
    Returns:
        任務創建結果
    """
    # 構建 content
    content = [{
        "type": "text",
        "text": prompt
    }]
    
    # 如果提供了圖片 URL，添加圖片內容 (圖生視頻)
    if image_url:
        content.append({
            "type": "image_url",
            "image_url": {"url": image_url}
        })
    
    try:
        result = client.content_generation.tasks.create(
            model=model,
            content=content,
            duration=duration,
            ratio=ratio,
            watermark=watermark,
            return_last_frame=return_last_frame
        )
        # 獲取任務ID - SDK 返回的可能是一個字符串或對象
        if hasattr(result, 'id'):
            task_id = result.id
        else:
            task_id = str(result)
        
        return {
            "success": True,
            "task_id": task_id,
            "response": result
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_task_status(client: Ark, task_id: str) -> dict:
    """
    查詢視頻生成任務狀態
    
    Args:
        client: Ark 客戶端
        task_id: 任務 ID
    
    Returns:
        任務狀態信息
    """
    try:
        result = client.content_generation.tasks.get(task_id=task_id)
        
        # 提取視頻 URL 和最後一幀 URL
        video_url = None
        last_frame_url = None
        
        if hasattr(result, 'content'):
            if hasattr(result.content, 'video_url'):
                video_url = result.content.video_url
            if hasattr(result.content, 'last_frame_url'):
                last_frame_url = result.content.last_frame_url
        
        return {
            "success": True,
            "task_id": result.id,
            "status": result.status,  # queued, running, succeeded, failed
            "model": result.model,
            "video_url": video_url,
            "last_frame_url": last_frame_url,
            "created_at": result.created_at,
            "updated_at": result.updated_at,
            "error": getattr(result, 'error', None),
            "response": result
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def wait_for_video(
    client: Ark,
    task_id: str,
    max_wait: int = 600,
    poll_interval: int = 5
) -> dict:
    """
    等待視頻生成完成
    
    Args:
        client: Ark 客戶端
        task_id: 任務 ID
        max_wait: 最大等待時間(秒)
        poll_interval: 輪詢間隔(秒)
    
    Returns:
        最終任務狀態
    """
    print(f"⏳ 等待視頻生成完成...")
    print(f"   任務ID: {task_id}")
    
    start_time = time.time()
    
    while time.time() - start_time < max_wait:
        status = get_task_status(client, task_id)
        
        if not status["success"]:
            print(f"❌ 查詢狀態失敗: {status['error']}")
            return status
        
        task_status = status["status"]
        elapsed = int(time.time() - start_time)
        
        if task_status == "succeeded":
            print(f"\n✅ 視頻生成成功!")
            print(f"   耗時: {elapsed}秒")
            if status["video_url"]:
                print(f"   視頻URL: {status['video_url']}")
            if status["last_frame_url"]:
                print(f"   尾幀URL: {status['last_frame_url']}")
            return status
        
        elif task_status == "failed":
            print(f"\n❌ 視頻生成失敗")
            if status["error"]:
                print(f"   錯誤: {status['error']}")
            return status
        
        else:
            # queued 或 running
            print(f"[{elapsed}s] 狀態: {task_status}...", end="\r", flush=True)
        
        time.sleep(poll_interval)
    
    print(f"\n⏱️ 等待超時 ({max_wait}秒)")
    return {"success": False, "error": "Timeout", "status": task_status}


def download_file(url: str, output_path: str) -> bool:
    """
    下載文件
    
    Args:
        url: 文件 URL
        output_path: 保存路徑
    
    Returns:
        是否成功
    """
    import requests
    
    try:
        response = requests.get(url, stream=True, timeout=120)
        response.raise_for_status()
        
        with open(output_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        return True
    except Exception as e:
        print(f"下載失敗: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Seedance 文生視頻工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 文生視頻
  python3 generate_video.py "一隻可愛的貓咪" --wait -o cat.mp4
  
  # 圖生視頻 (需要提供圖片 URL)
  python3 generate_video.py "貓咪動起來" --image-url https://example.com/cat.jpg --wait
  
  # 查詢任務狀態
  python3 generate_video.py --status <task_id>
        """
    )
    
    parser.add_argument("prompt", nargs="?", help="視頻描述提示詞")
    parser.add_argument("-m", "--model", default="doubao-seedance-1-5-pro-251215",
                       help="模型 ID (默認: doubao-seedance-1-5-pro-251215)")
    parser.add_argument("-o", "--output", default="output.mp4",
                       help="輸出文件路徑 (默認: output.mp4)")
    parser.add_argument("-d", "--duration", type=int, default=5,
                       help="視頻時長秒數 (默認: 5)")
    parser.add_argument("-r", "--ratio", default="16:9",
                       help="寬高比 (默認: 16:9, 可選: 9:16, 1:1, 4:3 等)")
    parser.add_argument("--watermark", action="store_true",
                       help="添加水印")
    parser.add_argument("--return-last-frame", action="store_true",
                       help="返回最後一幀圖片")
    parser.add_argument("--image-url",
                       help="首幀圖片 URL (圖生視頻時使用)")
    parser.add_argument("--wait", action="store_true",
                       help="等待視頻生成完成")
    parser.add_argument("--status",
                       help="查詢指定任務ID的狀態")
    
    args = parser.parse_args()
    
    # 初始化客戶端
    client = Ark(
        base_url=BASE_URL,
        api_key=API_KEY
    )
    
    # 查詢任務狀態模式
    if args.status:
        result = get_task_status(client, args.status)
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
        return
    
    # 創建視頻任務模式
    if not args.prompt:
        parser.error("需要提供提示詞 (或使用 --status 查詢任務)")
    
    print(f"🎬 創建視頻生成任務")
    print(f"   模型: {args.model}")
    print(f"   提示詞: {args.prompt}")
    print(f"   時長: {args.duration}秒")
    print(f"   比例: {args.ratio}")
    if args.image_url:
        print(f"   首幀圖片: {args.image_url}")
    
    # 創建任務
    result = create_video_task(
        client=client,
        model=args.model,
        prompt=args.prompt,
        duration=args.duration,
        ratio=args.ratio,
        watermark=args.watermark,
        return_last_frame=args.return_last_frame,
        image_url=args.image_url
    )
    
    if not result["success"]:
        print(f"❌ 創建任務失敗: {result['error']}")
        sys.exit(1)
    
    task_id = result["task_id"]
    print(f"✅ 任務已創建")
    print(f"   任務ID: {task_id}")
    
    # 等待完成並下載
    if args.wait:
        final_status = wait_for_video(client, task_id)
        
        if final_status.get("success") and final_status.get("video_url"):
            video_url = final_status["video_url"]
            print(f"\n📥 正在下載視頻...")
            
            if download_file(video_url, args.output):
                print(f"✅ 視頻已保存: {args.output}")
            else:
                print(f"❌ 下載視頻失敗")
                print(f"   視頻URL: {video_url}")
        else:
            print(f"❌ 視頻生成未完成或失敗")
            sys.exit(1)
    else:
        print(f"\n💡 使用以下命令查詢狀態和下載:")
        print(f"   python3 generate_video.py --status {task_id} --wait -o {args.output}")


if __name__ == "__main__":
    main()
