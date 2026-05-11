import { useState, useRef } from "react";
import { api } from "../../api/client";

interface Props {
  onSend: (text: string) => void;
  onVoiceSent?: (voiceUrl: string, transcript: string) => void;
  disabled?: boolean;
  placeholder?: string;
  showVoice?: boolean;
}

const QUICK_EMOJI = ["😊", "👍", "🙏", "😂", "❤️", "🎉", "💪", "✅", "🔥", "👏", "😄", "🥳"];

export function InputArea({ onSend, onVoiceSent, disabled, placeholder, showVoice }: Props) {
  const [text, setText] = useState("");
  const [showEmoji, setShowEmoji] = useState(false);
  const [recording, setRecording] = useState(false);
  const [uploading, setUploading] = useState(false);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const send = () => {
    const t = text.trim();
    if (!t || disabled) return;
    onSend(t);
    setText("");
    setShowEmoji(false);
  };

  const startRecording = async () => {
    if (recording) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      chunksRef.current = [];
      mr.ondataavailable = (e) => { if (e.data.size > 0) chunksRef.current.push(e.data); };
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        const file = new File([blob], `voice_${Date.now()}.webm`, { type: "audio/webm" });
        setUploading(true);
        try {
          const result = await api.upload<{ file_url: string; transcript: string }>("/voice/upload", file, "file");
          if (onVoiceSent) {
            onVoiceSent(result.file_url, result.transcript);
          } else {
            // 直接以文字形式发送转写内容（fallback）
            if (result.transcript) onSend(`[语音] ${result.transcript}`);
            else onSend("[语音消息]");
          }
        } finally {
          setUploading(false);
        }
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setRecording(true);
    } catch (e) {
      alert("无法访问麦克风，请检查浏览器权限");
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && recording) {
      mediaRecorderRef.current.stop();
      setRecording(false);
    }
  };

  return (
    <div className="input-area">
      {showEmoji && (
        <div className="emoji-panel">
          {QUICK_EMOJI.map((e) => (
            <span
              key={e}
              className="emoji-item"
              onClick={() => { setText((t) => t + e); textRef.current?.focus(); }}
            >
              {e}
            </span>
          ))}
        </div>
      )}
      <div className="input-toolbar">
        <button className="toolbar-btn" onClick={() => setShowEmoji((v) => !v)} title="Emoji">
          😊
        </button>
        {showVoice && (
          <button
            className={`toolbar-btn ${recording ? "recording" : ""}`}
            title={recording ? "停止录音" : "语音输入"}
            onMouseDown={startRecording}
            onMouseUp={stopRecording}
            onTouchStart={startRecording}
            onTouchEnd={stopRecording}
          >
            {uploading ? "⏳" : recording ? "⏹️" : "🎤"}
          </button>
        )}
        {recording && <span className="recording-hint">松开发送</span>}
      </div>
      <div className="input-row">
        <textarea
          ref={textRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={placeholder || "输入消息…（Enter 发送，Shift+Enter 换行）"}
          rows={2}
          disabled={disabled || recording || uploading}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send();
            }
          }}
        />
        <button className="send-btn" onClick={send} disabled={!text.trim() || disabled || recording}>
          发送
        </button>
      </div>
    </div>
  );
}
