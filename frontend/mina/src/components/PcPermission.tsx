import { useEffect, useRef, useState } from 'react';
import { downloadDeviceSetup, getDeviceStatus } from '../lib/jarvis';
import { setPcPermissionHost } from '../lib/pcConsent';

const primary = 'rounded-full border-2 border-[#A8651F] bg-[#A8651F] text-white font-medium uppercase tracking-widest px-6 py-2 text-sm hover:opacity-90 transition-opacity cursor-pointer';
const ghost = 'rounded-full border-2 border-[#D7E2EA] text-[#D7E2EA] font-medium uppercase tracking-widest px-6 py-2 text-sm hover:bg-[#D7E2EA]/10 transition-colors bg-transparent cursor-pointer';

type Stage = 'ask' | 'setup' | 'failed';

const isPhone = () => typeof navigator !== 'undefined' && /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);

export default function PcPermissionHost() {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [stage, setStage] = useState<Stage>('ask');
  const resolveRef = useRef<((ok: boolean) => void) | null>(null);

  const finish = (ok: boolean) => {
    const done = resolveRef.current;
    resolveRef.current = null;
    setOpen(false);
    done?.(ok);
  };

  useEffect(() => {
    setPcPermissionHost((why) => new Promise<boolean>((resolve) => {
      resolveRef.current?.(false);
      resolveRef.current = resolve;
      setReason(why);
      setStage('ask');
      setOpen(true);
    }));
    return () => {
      setPcPermissionHost(null);
      resolveRef.current?.(false);
      resolveRef.current = null;
    };
  }, []);

  // The modal closes by itself as soon as the PC connects.
  useEffect(() => {
    if (!open || stage === 'ask') return;
    let stop = false;
    const check = async () => {
      const status = await getDeviceStatus();
      if (!stop && status?.online) {
        stop = true;
        finish(true);
      }
    };
    void check();
    const timer = window.setInterval(() => { void check(); }, 3000);
    return () => { stop = true; window.clearInterval(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, stage]);

  if (!open) return null;

  const allow = async () => {
    const ok = await downloadDeviceSetup();
    setStage(ok ? 'setup' : 'failed');
  };

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="PC permission"
      onClick={() => finish(false)}
    >
      <div
        className="w-full max-w-lg rounded-[32px] border-2 border-[#D7E2EA]/40 p-6 text-[#D7E2EA]"
        style={{ background: '#0C0C0C' }}
        onClick={(e) => e.stopPropagation()}
      >
        {stage === 'ask' && (isPhone() ? (
          <>
            <h3 className="font-black uppercase tracking-tight text-2xl mb-2">PC features need a Windows PC</h3>
            <p className="font-light text-sm leading-relaxed opacity-85 mb-5">
              You are on a phone or tablet, so JARVIS cannot {reason} here. Opening and closing apps, PC stats, volume, screen and the PC speaker need the Device Agent on a Windows PC.
              Chat, web search, memory and pictures work on this device.
            </p>
            <div className="flex flex-wrap gap-3">
              <button type="button" className={ghost} onClick={() => finish(false)}>Close</button>
            </div>
          </>
        ) : (
          <>
            <h3 className="font-black uppercase tracking-tight text-2xl mb-2">Allow JARVIS on this PC?</h3>
            <p className="font-light text-sm leading-relaxed opacity-85 mb-5">
              JARVIS needs the Device Agent on your PC to {reason}. Allow this PC to connect?
            </p>
            <p className="font-light text-xs leading-relaxed opacity-75 mb-5">
              The Device Agent is available for Windows only. macOS and Linux are not supported yet.
            </p>
            <div className="flex flex-wrap gap-3">
              <button type="button" className={primary} onClick={() => { void allow(); }}>Allow</button>
              <button type="button" className={ghost} onClick={() => finish(false)}>Not now</button>
            </div>
          </>
        ))}
        {stage === 'setup' && (
          <>
            <h3 className="font-black uppercase tracking-tight text-2xl mb-2">One step on this PC</h3>
            <p className="font-light text-sm leading-relaxed opacity-85 mb-2">
              The installer <b>JARVIS-Setup.exe</b> is downloaded. Open it on this Windows PC, press Yes on the Windows prompt, and enter this server URL, your username and password.
            </p>
            <p className="font-light text-sm leading-relaxed opacity-70 mb-4">
              It starts the agent now and starts it again with every Windows login. You never need to start it again.
            </p>
            <p className="text-[11px] uppercase tracking-widest opacity-70 mb-4">Waiting for this PC to connect…</p>
            <button type="button" className={ghost} onClick={() => finish(false)}>Close</button>
          </>
        )}
        {stage === 'failed' && (
          <>
            <h3 className="font-black uppercase tracking-tight text-2xl mb-2">Setup file not made</h3>
            <p className="font-light text-sm leading-relaxed opacity-85 mb-4">
              Open Settings → Connect your PC and use the command there.
            </p>
            <button type="button" className={ghost} onClick={() => finish(false)}>Close</button>
          </>
        )}
      </div>
    </div>
  );
}
