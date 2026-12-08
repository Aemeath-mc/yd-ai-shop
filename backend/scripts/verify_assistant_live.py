import argparse
import json
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.shopping_guide import guide_checkpointer, run_agent
from app.db.postgres import SessionLocal
from app.models.assistant import AssistantCheckoutDraft, AssistantOperation, AssistantSession
from app.service.assistant_service import create_session, verified_answer
from app.service.assistant_tool_service import GuideContext
from app.service.assistant_voice_service import synthesize, transcribe


def main():
    parser = argparse.ArgumentParser(description="只读模型联调，不创建订单或操作购物车")
    parser.add_argument("--voice", action="store_true", help="使用指定Omni模型生成语音并回传转写")
    arguments = parser.parse_args()
    with SessionLocal() as db:
        session_data = create_session(db, None)
        session_id = session_data["session_id"]
        row = db.get(AssistantSession, session_id)
        request_id = uuid4().hex
        row.running_request = request_id
        db.commit()
    events = []
    context = GuideContext(session_id, request_id, None, {}, SessionLocal,
                           lambda kind, data: events.append({"type": kind, "payload": data}),
                           message="请推荐300元以内的耳机，按照真实匹配数量推荐，不要其他商品")
    try:
        answer = verified_answer(context, run_agent(context))
        assert any(event["type"] == "recommendations" for event in events), "模型未查询商品工具"
        assert all(result["result"].get("status") != "error" for result in context.results), context.results
        print(json.dumps({"model": "qwen-plus", "tools": [result["tool"] for result in context.results],
                          "answer": answer, "recommendations": context.state.get("recommendations")}, ensure_ascii=True))
        if arguments.voice:
            audio = synthesize("你好，请告诉我想买什么。")
            import io
            import wave
            with wave.open(io.BytesIO(audio), "rb") as source:
                raw = source.readframes(source.getnframes())
                original_rate = source.getframerate()
            if original_rate != 16000:
                import struct
                samples = struct.unpack("<" + "h" * (len(raw) // 2), raw)
                resampled = [samples[min(int(index * original_rate / 16000), len(samples) - 1)]
                             for index in range(int(len(samples) * 16000 / original_rate))]
                raw = struct.pack("<" + "h" * len(resampled), *resampled)
            recording = io.BytesIO()
            with wave.open(recording, "wb") as target:
                target.setnchannels(1); target.setsampwidth(2); target.setframerate(16000); target.writeframes(raw)
            text = transcribe(recording.getvalue())
            assert "买" in text, text
            print(json.dumps({"voice_model": "qwen3.5-omni-flash", "audio_bytes": len(audio), "transcription": text}, ensure_ascii=True))
    finally:
        with guide_checkpointer() as saver:
            saver.delete_thread(session_id)
        with SessionLocal() as db:
            db.query(AssistantCheckoutDraft).filter(AssistantCheckoutDraft.session_id == session_id).delete()
            db.query(AssistantOperation).filter(AssistantOperation.session_id == session_id).delete()
            db.query(AssistantSession).filter(AssistantSession.id == session_id).delete()
            db.commit()


if __name__ == "__main__":
    main()
