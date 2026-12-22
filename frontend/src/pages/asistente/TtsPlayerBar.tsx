import { useEffect, useRef, useState } from "react";
import { PauseIcon, PlayIcon } from "../../components/NavIcons";

const SPEED_STEPS = [1, 1.25, 1.5] as const;

function fmtAudioTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "0:00";
  }
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

export function TtsPlayerBar({
  loading,
  audioUrl,
  onClose,
}: {
  loading: boolean;
  audioUrl: string | null;
  onClose: () => void;
}) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  const [rateIdx, setRateIdx] = useState(0);
  const rate = SPEED_STEPS[rateIdx] ?? 1;

  useEffect(() => {
    const el = audioRef.current;
    if (!el || !audioUrl) {
      return;
    }
    el.playbackRate = rate;
  }, [audioUrl, rate]);

  useEffect(() => {
    const el = audioRef.current;
    if (!el || !audioUrl) {
      return;
    }
    const maybePlay = el.play?.();
    if (maybePlay && typeof maybePlay.then === "function") {
      maybePlay.then(() => setPlaying(true)).catch(() => setPlaying(false));
    }
  }, [audioUrl]);

  if (loading) {
    return (
      <div className="tts-player-bar is-loading">
        <span className="trace-orb" aria-hidden="true" />
        <span className="tts-status-text">Preparando audio…</span>
        <button type="button" className="tts-close-btn" aria-label="Cerrar audio" onClick={onClose}>
          ×
        </button>
      </div>
    );
  }
  if (!audioUrl) {
    return null;
  }

  const pct = duration > 0 ? Math.min(100, (current / duration) * 100) : 0;

  function togglePlay(): void {
    const el = audioRef.current;
    if (!el) {
      return;
    }
    if (el.paused) {
      void el.play?.().catch(() => {});
      setPlaying(true);
    } else {
      el.pause?.();
      setPlaying(false);
    }
  }

  function handleSeek(nextPct: number): void {
    const el = audioRef.current;
    if (!el || duration <= 0) {
      return;
    }
    const target = (nextPct / 100) * duration;
    el.currentTime = target;
    setCurrent(target);
  }

  return (
    <div className={`tts-player-bar${playing ? " is-playing" : ""}`}>
      <audio
        ref={audioRef}
        src={audioUrl}
        hidden
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
        onTimeUpdate={(e) => {
          setCurrent(e.currentTarget.currentTime || 0);
          setDuration(e.currentTarget.duration || duration);
        }}
        onEnded={() => {
          setPlaying(false);
          setCurrent(0);
        }}
      />
      <button
        type="button"
        className={`tts-play-btn${playing ? " is-playing" : ""}`}
        aria-label={playing ? "Pausar" : "Reproducir"}
        onClick={togglePlay}
      >
        {playing ? <PauseIcon /> : <PlayIcon />}
      </button>
      <input
        type="range"
        className="tts-seek"
        min={0}
        max={100}
        step={0.5}
        value={pct}
        aria-label="Posición del audio"
        onChange={(e) => handleSeek(Number(e.target.value))}
      />
      <span className="tts-time">
        {fmtAudioTime(current)} / {fmtAudioTime(duration)}
      </span>
      <button
        type="button"
        className="tts-speed-btn"
        title="Cambiar velocidad"
        onClick={() => setRateIdx((prev) => (prev + 1) % SPEED_STEPS.length)}
      >
        {rate === 1 ? "1×" : `${rate}×`}
      </button>
      <button type="button" className="tts-close-btn" aria-label="Cerrar audio" onClick={onClose}>
        ×
      </button>
    </div>
  );
}
