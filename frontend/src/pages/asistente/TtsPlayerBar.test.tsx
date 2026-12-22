import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { TtsPlayerBar } from "./TtsPlayerBar";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("renders loading state and allows closing", () => {
  const onClose = vi.fn();
  render(<TtsPlayerBar loading audioUrl={null} onClose={onClose} />);
  expect(screen.getByText("Preparando audio…")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Cerrar audio" }));
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("controls playback, seek, speed cycling, metadata, ended, and close", () => {
  const onClose = vi.fn();
  const { container } = render(
    <TtsPlayerBar loading={false} audioUrl="blob:audio-1" onClose={onClose} />,
  );
  const audio = container.querySelector("audio") as HTMLAudioElement;
  Object.defineProperty(audio, "duration", { configurable: true, value: 120 });
  Object.defineProperty(audio, "currentTime", { configurable: true, writable: true, value: 30 });
  Object.defineProperty(audio, "paused", { configurable: true, writable: true, value: true });
  audio.play = vi.fn(async () => {
    Object.defineProperty(audio, "paused", { configurable: true, writable: true, value: false });
  });
  audio.pause = vi.fn(() => {
    Object.defineProperty(audio, "paused", { configurable: true, writable: true, value: true });
  });

  fireEvent.loadedMetadata(audio);
  fireEvent.timeUpdate(audio);
  expect(screen.getByText("0:30 / 2:00")).toBeInTheDocument();

  const seek = screen.getByLabelText("Posición del audio");
  fireEvent.change(seek, { target: { value: "50" } });
  expect(audio.currentTime).toBe(60);

  fireEvent.click(screen.getByRole("button", { name: "Reproducir" }));
  expect(audio.play).toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Pausar" }));
  expect(audio.pause).toHaveBeenCalled();

  const speedBtn = screen.getByRole("button", { name: "1×" });
  fireEvent.click(speedBtn);
  expect(screen.getByRole("button", { name: "1.25×" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "1.25×" }));
  expect(screen.getByRole("button", { name: "1.5×" })).toBeInTheDocument();

  fireEvent.ended(audio);
  expect(screen.getByText("0:00 / 2:00")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Cerrar audio" }));
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("renders null when idle with no audioUrl", () => {
  const { container } = render(<TtsPlayerBar loading={false} audioUrl={null} onClose={vi.fn()} />);
  expect(container.firstChild).toBeNull();
});
