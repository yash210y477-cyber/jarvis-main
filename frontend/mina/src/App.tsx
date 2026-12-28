import { useEffect } from 'react';
import HeroSection from './components/Hero';
import Dashboard from './components/Dashboard';
import Chat from './components/Chat';
import Panels from './components/Panels';
import PcPermissionHost from './components/PcPermission';
import { JarvisProvider, useJarvis } from './state';

function ServerBanner() {
  const { serverNote, retryServer } = useJarvis();
  if (!serverNote) return null;
  return (
    <div role="status" className="sticky top-0 z-50 flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm" style={{ background: '#3A1F05', color: '#F5E9D7', borderBottom: '1px solid #A8651F' }}>
      <span className="font-light">{serverNote}</span>
      <button type="button" onClick={retryServer} className="rounded-full border-2 border-[#F5E9D7]/70 px-4 py-1 text-[11px] uppercase tracking-widest bg-transparent text-[#F5E9D7] cursor-pointer hover:bg-white/10">Retry</button>
    </div>
  );
}

function NotFound() {
  return (
    <main style={{ background: '#0C0C0C', color: '#D7E2EA', minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: '16px', padding: '24px', textAlign: 'center', fontFamily: "'Kanit', sans-serif" }}>
      <div style={{ fontSize: 'clamp(4rem, 18vw, 10rem)', fontWeight: 900, lineHeight: 1 }}>404</div>
      <p style={{ opacity: 0.8 }}>This page does not exist.</p>
      <a href="/" style={{ color: '#D9963A', textDecoration: 'underline' }}>Go to JARVIS</a>
    </main>
  );
}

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

  // Any path other than the app itself shows a clear 404 page.
  if (window.location.pathname !== '/' && window.location.pathname !== '/index.html') return <NotFound />;

  return (
    <JarvisProvider>
      <ServerBanner />
      <PcPermissionHost />
      <main style={{ background: '#0C0C0C', overflowX: 'clip', fontFamily: "'Kanit', sans-serif" }}>
        <HeroSection />
        <Dashboard />
        <Chat />
        <Panels />
      </main>
    </JarvisProvider>
  );
}
