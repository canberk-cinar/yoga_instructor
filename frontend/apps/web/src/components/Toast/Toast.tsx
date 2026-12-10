import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";

const ToastContext = createContext<(message: string) => void>(() => {});

/** One short message at the bottom of the screen, announced politely to screen readers. */
export function ToastProvider({ children, duration = 2800 }: { children: ReactNode; duration?: number }) {
  const [message, setMessage] = useState("");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const show = useCallback(
    (text: string) => {
      clearTimeout(timer.current);
      setMessage(text);
      timer.current = setTimeout(() => setMessage(""), duration);
    },
    [duration],
  );
  useEffect(() => () => clearTimeout(timer.current), []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div
        role="status"
        aria-live="polite"
        onClick={() => setMessage("")}
        style={{
          position: "fixed",
          left: "50%",
          bottom: 24,
          transform: "translateX(-50%)",
          zIndex: 50,
          maxWidth: "86%",
          padding: message ? "12px 18px" : 0,
          borderRadius: 14,
          background: message ? "var(--color-inverse)" : "transparent",
          color: "var(--color-on-inverse)",
          fontSize: 14,
          boxShadow: message ? "0 8px 24px rgba(23,25,28,0.25)" : "none",
        }}
      >
        {message}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
