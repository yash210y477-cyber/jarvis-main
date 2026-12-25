import { useEffect } from 'react';
import HeroSection from './components/Hero';
import Dashboard from './components/Dashboard';
import Chat from './components/Chat';
import Panels from './components/Panels';
import { JarvisProvider } from './state';

export default function App() {
  // A refresh or Back on a #section link lands on that section again.
  useEffect(() => {
    const jump = () => {
      const id = decodeURIComponent(window.location.hash.slice(1));
      if (!id) return;
      const target = document.getElementById(id);
      if (target) target.scrollIntoView({ block: 'start' });
    };
    const timer = window.setTimeout(jump, 60);
    window.addEventListener('hashchange', jump);
    return () => { window.clearTimeout(timer); window.removeEventListener('hashchange', jump); };
  }, []);

  return (
    <JarvisProvider>
      <main style={{ background: '#0C0C0C', overflowX: 'clip', fontFamily: "'Kanit', sans-serif" }}>
        <HeroSection />
        <Dashboard />
        <Chat />
        <Panels />
      </main>
    </JarvisProvider>
  );
}
