import { useEffect, useRef } from "react";

interface Props {
  mode?: "hero" | "ambient";
}

const TOKENS = [
  "研",
  "证",
  "源",
  "引",
  "查",
  "写",
  "审",
  "P",
  "R",
  "W",
  "V",
  "01",
  "10",
  "{}",
  "[]",
  "#",
  "@",
  "AI",
  "SQL",
  "SSE",
  "API",
  "MD",
  "SRC",
  "REF",
];

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function SignalField({ mode = "hero" }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");

    if (!canvas || !context) {
      return;
    }

    const drawingCanvas = canvas;
    const drawingContext = context;
    let frameTimer: number | null = null;
    let width = 0;
    let height = 0;
    let columns: number[] = [];
    const fontSize = mode === "hero" ? 18 : 15;
    const speed = mode === "hero" ? 52 : 86;
    const opacity = mode === "hero" ? 0.16 : 0.09;
    const reducedMotion = prefersReducedMotion();

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = Math.max(window.innerHeight, document.documentElement.scrollHeight);
      drawingCanvas.width = Math.floor(width * dpr);
      drawingCanvas.height = Math.floor(height * dpr);
      drawingCanvas.style.width = `${width}px`;
      drawingCanvas.style.height = `${height}px`;
      drawingContext.setTransform(dpr, 0, 0, dpr, 0, 0);
      columns = Array.from({ length: Math.ceil(width / fontSize) }, () => Math.random() * height);
    }

    function drawFrame(isStatic = false) {
      drawingContext.fillStyle = isStatic ? "rgba(0, 0, 0, 0.82)" : "rgba(0, 0, 0, 0.11)";
      drawingContext.fillRect(0, 0, width, height);
      drawingContext.font = `${fontSize}px "IBM Plex Mono", "Noto Sans SC", monospace`;
      drawingContext.textBaseline = "top";

      for (let index = 0; index < columns.length; index += 1) {
        const x = index * fontSize;
        const y = columns[index];
        const token = TOKENS[Math.floor(Math.random() * TOKENS.length)];
        const glow = Math.random() > 0.985;
        drawingContext.fillStyle = glow ? "rgba(232, 255, 124, 0.72)" : `rgba(214, 224, 220, ${opacity})`;
        drawingContext.fillText(token, x, y);

        if (!isStatic) {
          columns[index] = y > height + fontSize && Math.random() > 0.972 ? 0 : y + fontSize;
        }
      }
    }

    resize();
    drawFrame(true);

    if (!reducedMotion) {
      frameTimer = window.setInterval(() => drawFrame(false), speed);
    }

    window.addEventListener("resize", resize);

    return () => {
      if (frameTimer !== null) {
        window.clearInterval(frameTimer);
      }
      window.removeEventListener("resize", resize);
    };
  }, [mode]);

  return <canvas ref={canvasRef} className={`signal-field signal-field-${mode}`} aria-hidden="true" />;
}
