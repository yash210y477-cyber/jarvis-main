import { useMemo, type ElementType, type ReactNode, type CSSProperties } from 'react';
import { motion } from 'framer-motion';

type FadeProps = { children: ReactNode; delay?: number; duration?: number; x?: number; y?: number; as?: ElementType; className?: string; style?: CSSProperties };
export function FadeIn({ children, delay = 0, duration = 0.7, x = 0, y = 30, as = 'div', className, style }: FadeProps) {
  const Comp = useMemo(() => motion.create(as as any), [as]) as any;
  return (
    <Comp className={className} style={style}
      initial={{ opacity: 0, x, y }} whileInView={{ opacity: 1, x: 0, y: 0 }}
      viewport={{ once: true, margin: '50px', amount: 0 }}
      transition={{ duration, delay, ease: [0.25, 0.1, 0.25, 1] }}>
      {children}
    </Comp>
  );
}

export function ContactButton({ className = '', label = 'Contact Me', onClick }: { className?: string; label?: string; onClick?: () => void }) {
  return (
    <button
      onClick={onClick}
      className={`contact-btn rounded-full text-white font-medium uppercase tracking-widest px-8 py-3 sm:px-10 sm:py-3.5 md:px-12 md:py-4 text-xs sm:text-sm md:text-base cursor-pointer border-0 ${className}`}
      style={{
        background: 'linear-gradient(123deg, #1B120A 7%, #6B3F1D 37%, #A8651F 72%, #D9963A 100%)',
        boxShadow: '0px 4px 4px rgba(168, 101, 31, 0.25), 4px 4px 12px #A8651F inset',
        outline: '2px solid white', outlineOffset: '-3px',
      }}>
      {label}
    </button>
  );
}

