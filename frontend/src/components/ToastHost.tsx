import { useEffect, useRef, useState } from "react";
import { subscribeToast } from "../lib/assistantStorage";

const TOAST_DURATION_MS = 2600;

export function ToastHost() {
  const [message, setMessage] = useState("");
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const unsub = subscribeToast((nextMsg) => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
      setMessage(nextMsg);
      timerRef.current = setTimeout(() => {
        setMessage("");
        timerRef.current = null;
      }, TOAST_DURATION_MS);
    });
    return () => {
      unsub();
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  return (
    <div className="toast" id="toast" role="status" aria-live="polite" hidden={!message}>
      {message}
    </div>
  );
}
