import { useCallback, useEffect, useState } from 'react';
import { Platform } from 'react-native';

interface BeforeInstallPromptEvent extends Event {
  readonly platforms: string[];
  prompt: () => Promise<void>;
  readonly userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>;
}

interface NavigatorWithStandalone extends Navigator {
  standalone?: boolean;
}

interface WindowWithPwaPrompt extends Window {
  __pwaDeferredPrompt?: BeforeInstallPromptEvent | null;
}

export interface PwaInstallState {
  canInstall: boolean;
  isIosSafari: boolean;
  isInstalled: boolean;
  dismissed: boolean;
  promptInstall: () => Promise<void>;
  dismiss: () => void;
}

export function usePwaInstall(): PwaInstallState {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') {
      return null;
    }
    return (window as WindowWithPwaPrompt).__pwaDeferredPrompt ?? null;
  });
  const [isIosSafari, setIsIosSafari] = useState<boolean>(false);
  const [isInstalled, setIsInstalled] = useState<boolean>(false);
  const [dismissed, setDismissed] = useState<boolean>(false);

  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') {
      return;
    }

    const win = window as WindowWithPwaPrompt;
    const nav = win.navigator as NavigatorWithStandalone;
    const standalone =
      win.matchMedia?.('(display-mode: standalone)').matches === true ||
      nav.standalone === true;

    if (standalone) {
      setIsInstalled(true);
      return;
    }

    if (win.__pwaDeferredPrompt) {
      setDeferredPrompt(win.__pwaDeferredPrompt);
    }

    const ua = nav.userAgent || '';
    const isIos = /iPad|iPhone|iPod/.test(ua);
    const isWebkit = /WebKit/.test(ua);
    const isOtherIosBrowser = /CriOS|FxiOS|OPiOS|EdgiOS/.test(ua);
    if (isIos && isWebkit && !isOtherIosBrowser) {
      setIsIosSafari(true);
    }

    const handlePromptReady = () => {
      if (win.__pwaDeferredPrompt) {
        setDeferredPrompt(win.__pwaDeferredPrompt);
      }
    };

    const handleBeforeInstallPrompt = (event: Event) => {
      event.preventDefault();
      const promptEvent = event as BeforeInstallPromptEvent;
      win.__pwaDeferredPrompt = promptEvent;
      setDeferredPrompt(promptEvent);
    };

    const handleAppInstalled = () => {
      win.__pwaDeferredPrompt = null;
      setIsInstalled(true);
      setDeferredPrompt(null);
    };

    win.addEventListener('pwa-prompt-ready', handlePromptReady);
    win.addEventListener('pwa-app-installed', handleAppInstalled);
    win.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
    win.addEventListener('appinstalled', handleAppInstalled);

    return () => {
      win.removeEventListener('pwa-prompt-ready', handlePromptReady);
      win.removeEventListener('pwa-app-installed', handleAppInstalled);
      win.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
      win.removeEventListener('appinstalled', handleAppInstalled);
    };
  }, []);

  const promptInstall = useCallback(async () => {
    const win = typeof window !== 'undefined' ? (window as WindowWithPwaPrompt) : null;
    const activePrompt = deferredPrompt ?? win?.__pwaDeferredPrompt ?? null;
    if (!activePrompt) return;
    await activePrompt.prompt();
    try {
      const choice = await activePrompt.userChoice;
      if (choice.outcome === 'accepted') {
        setIsInstalled(true);
      }
    } finally {
      if (win) {
        win.__pwaDeferredPrompt = null;
      }
      setDeferredPrompt(null);
    }
  }, [deferredPrompt]);

  const dismiss = useCallback(() => {
    setDismissed(true);
  }, []);

  return {
    canInstall: Boolean(deferredPrompt) && !isInstalled,
    isIosSafari: isIosSafari && !isInstalled,
    isInstalled,
    dismissed,
    promptInstall,
    dismiss,
  };
}
