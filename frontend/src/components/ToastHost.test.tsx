import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { showToast } from "../lib/assistantStorage";
import { ToastHost } from "./ToastHost";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

test("displays toast notifications and clears them after timeout", () => {
  vi.useFakeTimers();
  render(<ToastHost />);
  const el = screen.getByRole("status", { hidden: true });
  expect(el).toHaveAttribute("hidden");

  act(() => {
    showToast("Primera alerta");
  });
  expect(el).not.toHaveAttribute("hidden");
  expect(el).toHaveTextContent("Primera alerta");

  act(() => {
    showToast("Segunda alerta");
  });
  expect(el).toHaveTextContent("Segunda alerta");

  act(() => {
    vi.advanceTimersByTime(3000);
  });
  expect(el).toHaveAttribute("hidden");
});
