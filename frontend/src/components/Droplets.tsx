// Ambient background eye-candy: slow-rising droplets. Purely decorative.
const DROPS = Array.from({ length: 14 }, (_, i) => i);

export function Droplets() {
  return (
    <div
      aria-hidden
      className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
    >
      {DROPS.map((i) => {
        const left = (i * 7.3 + 4) % 100;
        const delay = (i % 7) * 1.4;
        const dur = 9 + (i % 5) * 2.5;
        const size = 4 + (i % 4) * 3;
        return (
          <span
            key={i}
            className="absolute rounded-full"
            style={{
              left: `${left}%`,
              bottom: "-20px",
              width: size,
              height: size,
              background:
                "radial-gradient(circle at 30% 30%, rgba(127,212,232,0.9), rgba(31,159,196,0.15))",
              animation: `drift ${dur}s linear ${delay}s infinite`,
            }}
          />
        );
      })}
    </div>
  );
}
