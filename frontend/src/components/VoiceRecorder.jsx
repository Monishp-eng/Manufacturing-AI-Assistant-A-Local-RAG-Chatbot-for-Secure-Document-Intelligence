import React, { useEffect, useRef, useState } from 'react';
import { voiceQuery } from '../utils/voiceApi';
import { useChatStore } from '../context/chatStore';

export function VoiceRecorder({ inputValue, onInputChange, onQuerySubmit, abortControllerRef }) {
  const { sessionId, setLoading, loading } = useChatStore();
  
  // Voice states: 'idle', 'listening', 'paused', 'transcribing'
  const [voiceState, setVoiceState] = useState('idle');
  const [liveTranscript, setLiveTranscript] = useState('');
  const [voiceError, setVoiceError] = useState(null);

  // Fallback to local offline backend voice engine if browser speech API gets blocked/network errors
  const [useBackendFallback, setUseBackendFallback] = useState(false);

  const recognitionRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const streamRef = useRef(null);
  const silenceTimerRef = useRef(null);
  const [audioVolume, setAudioVolume] = useState([2, 2, 2, 2, 2, 2, 2, 2]);

  // Simulated premium waveform visualizer effect
  useEffect(() => {
    let timer;
    if (voiceState === 'listening') {
      timer = setInterval(() => {
        setAudioVolume(
          Array.from({ length: 8 }, () => Math.floor(Math.random() * 16) + 4)
        );
      }, 90);
    } else {
      setAudioVolume([2, 2, 2, 2, 2, 2, 2, 2]);
    }
    return () => clearInterval(timer);
  }, [voiceState]);

  const resetSilenceTimer = () => {
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
    }
    // Silence detection: automatically pause speech recognition after 5 seconds of silence
    silenceTimerRef.current = setTimeout(() => {
      if (voiceState === 'listening') {
        handlePause();
        setVoiceError('Paused due to silence');
      }
    }, 5000);
  };

  const clearSilenceTimer = () => {
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
  };

  const cleanupStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const startListening = () => {
    setVoiceError(null);
    setLiveTranscript('');
    clearSilenceTimer();

    // Browser Security Context check: Gated behind HTTPS or localhost/127.0.0.1
    const isSecureContext = window.isSecureContext || window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
    if (!isSecureContext) {
      setVoiceError('Insecure HTTP context. Use 127.0.0.1 or localhost for mic access.');
      return;
    }

    // Check if we are in local backend fallback mode
    if (useBackendFallback) {
      startBackendRecording();
      return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setVoiceError('Browser Speech API not supported. Using local engine...');
      setUseBackendFallback(true);
      setTimeout(startBackendRecording, 200);
      return;
    }

    let rec;
    try {
      rec = new SpeechRecognition();
    } catch (e) {
      console.warn('SpeechRecognition construction blocked by browser:', e);
      setVoiceError('Browser Speech recognition is blocked. Using local mic...');
      setUseBackendFallback(true);
      setTimeout(startBackendRecording, 200);
      return;
    }
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = 'en-US';

    rec.onstart = () => {
      setVoiceState('listening');
      resetSilenceTimer();
    };

    rec.onresult = (event) => {
      resetSilenceTimer();
      let interimTranscript = '';
      let finalTranscript = '';
      
      for (let i = event.resultIndex; i < event.results.length; ++i) {
        if (event.results[i].isFinal) {
          finalTranscript += event.results[i][0].transcript;
        } else {
          interimTranscript += event.results[i][0].transcript;
        }
      }
      
      let text = finalTranscript + interimTranscript;
      
      if (text) {
        text = text.charAt(0).toUpperCase() + text.slice(1);
      }

      setLiveTranscript(text);
      if (onInputChange) {
        onInputChange(text);
      }
    };

    rec.onerror = (err) => {
      console.warn('SpeechRecognition error:', err.error);
      if (err.error === 'network') {
        // Critical: Cloud speech recognition is offline or blocked by corporate firewalls
        setVoiceError('Network speech blocked. Switching to local offline engine...');
        setUseBackendFallback(true);
        handleCancel();
        // Automatically start backend voice recording fallback
        setTimeout(startBackendRecording, 800);
      } else if (err.error === 'no-speech') {
        // Let silence timer handle it
      } else if (err.error === 'not-allowed') {
        setVoiceError('Microphone permission blocked.');
        handleCancel();
      } else {
        setVoiceError(`Speech error: ${err.error}`);
        handleCancel();
      }
    };

    rec.onend = () => {
      setVoiceState((state) => {
        if (state === 'listening') {
          return 'paused';
        }
        return state;
      });
    };

    recognitionRef.current = rec;
    
    try {
      rec.start();
    } catch (e) {
      console.warn('Failed to start SpeechRecognition:', e);
      setUseBackendFallback(true);
      startBackendRecording();
    }
  };

  // LOCAL OFFLINE WHISPER BACKEND TRANSCRIBER FALLBACK
  const startBackendRecording = async () => {
    setVoiceError(null);
    setLiveTranscript('');
    audioChunksRef.current = [];
    clearSilenceTimer();
    setVoiceState('listening');

    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setVoiceError('Microphone access not supported on this browser/origin.');
        setVoiceState('idle');
        return;
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const mediaRecorder = new MediaRecorder(stream, { mimeType: 'audio/webm' });
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = async () => {
        cleanupStream();
        clearSilenceTimer();

        // Start transcribing backend request
        setVoiceState('transcribing');
        
        const controller = new AbortController();
        if (abortControllerRef) {
          abortControllerRef.current = controller;
        }

        try {
          const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
          if (!audioBlob || audioBlob.size === 0) {
            setVoiceError('No audio recorded.');
            setVoiceState('idle');
            return;
          }

          setLoading(true);
          const response = await voiceQuery({
            audioBlob,
            sessionId,
            pushToTalk: true,
            safetyMode: true,
            signal: controller.signal,
          });

          const transcript = response.transcript || '';
          if (transcript) {
            // Auto types backend local Whisper transcription directly into chat composer input!
            setLiveTranscript(transcript);
            if (onInputChange) {
              onInputChange(transcript);
            }
          } else {
            setVoiceError('No speech detected offline.');
          }
        } catch (error) {
          console.error(error);
          if (controller.signal.aborted || error.name === 'AbortError' || error.message?.includes('aborted')) {
            setVoiceError('Transcription cancelled.');
          } else {
            setVoiceError('Offline transcription failed.');
          }
        } finally {
          setLoading(false);
          setVoiceState('idle');
          if (abortControllerRef && abortControllerRef.current === controller) {
            abortControllerRef.current = null;
          }
        }
      };

      mediaRecorder.start(200);
    } catch (error) {
      console.warn('Local microphone access denied:', error);
      setVoiceError('Microphone access denied.');
      setVoiceState('idle');
    }
  };

  const handlePause = () => {
    clearSilenceTimer();
    if (useBackendFallback) {
      // Offline pause is standard stop
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
    } else {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch (e) {
          console.warn(e);
        }
      }
      setVoiceState('paused');
    }
  };

  const handleResume = () => {
    setVoiceError(null);
    startListening();
  };

  const handleKeepText = () => {
    clearSilenceTimer();
    if (useBackendFallback) {
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
    } else {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch (e) {
          console.warn(e);
        }
      }
      // Save transcript
      if (liveTranscript && onInputChange) {
        onInputChange(liveTranscript);
      }
      setVoiceState('idle');
    }
  };

  const handleCancel = () => {
    clearSilenceTimer();
    if (useBackendFallback) {
      cleanupStream();
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.onstop = null; // Discard onstop triggers
        mediaRecorderRef.current.stop();
      }
    } else {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch (e) {
          console.warn(e);
        }
      }
    }
    if (onInputChange) onInputChange('');
    setLiveTranscript('');
    setVoiceState('idle');
  };

  useEffect(() => {
    return () => {
      clearSilenceTimer();
      cleanupStream();
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch (e) {
          // ignore
        }
      }
    };
  }, []);

  const activeWaveStyle = (height) => ({
    height: `${height}px`,
    transition: 'height 100ms ease-out',
  });

  return (
    <div className="flex items-center gap-1 select-none relative">
      
      {/* Sleek Glassmorphic ChatGPT-Style voice control bar */}
      {voiceState !== 'idle' && (
        <div className="absolute right-0 bottom-14 rounded-2xl border border-white/5 bg-zinc-950/90 backdrop-blur-2xl px-5 py-4 shadow-[0_10px_50px_rgba(0,0,0,0.5)] w-80 flex flex-col gap-4.5 z-50 animate-fade-up">
          
          {/* Header & States */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                {voiceState === 'listening' ? (
                  <>
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75"></span>
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-red-500"></span>
                  </>
                ) : voiceState === 'transcribing' ? (
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-blue-500 animate-pulse"></span>
                ) : (
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-amber-500"></span>
                )}
              </span>
              <span className="text-[10px] uppercase font-mono tracking-widest text-zinc-400 font-bold">
                {voiceState === 'listening' ? 'Listening' : voiceState === 'transcribing' ? 'Transcribing' : 'Paused'}
              </span>
            </div>
            
            {/* Smooth Dynamic Waveform Visualizer */}
            <div className="flex items-end gap-0.5 h-6">
              {audioVolume.map((vol, idx) => (
                <div 
                  key={idx} 
                  className={`w-0.5 rounded-full ${voiceState === 'listening' ? 'bg-blue-500' : 'bg-zinc-700'}`} 
                  style={activeWaveStyle(voiceState === 'listening' ? vol : 2)} 
                />
              ))}
            </div>
          </div>

          {/* Streaming Transcript Preview Container */}
          <div className="bg-zinc-900/60 border border-white/5 rounded-xl px-3 py-2.5 min-h-[60px] max-h-[100px] overflow-y-auto">
            <p className="text-xs text-zinc-300 italic leading-relaxed text-left">
              {liveTranscript || (voiceState === 'listening' ? (useBackendFallback ? 'Recording locally (offline mode)...' : 'Speak now...') : 'Speech paused.')}
            </p>
          </div>

          {/* Mode Tag */}
          <div className="text-[9px] font-mono text-zinc-500 text-left">
            Engine: {useBackendFallback ? 'Local Offline Whisper' : 'Live Browser Dictation'}
          </div>

          {/* Control Options */}
          <div className="flex gap-2">
            
            {/* PAUSE / RESUME */}
            {voiceState === 'listening' ? (
              <button
                type="button"
                onClick={handlePause}
                className="flex-1 flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 active:scale-[0.98] text-[10px] font-bold text-zinc-300 transition-all border border-white/5"
                title="Pause recording"
              >
                <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M10 9v6m4-6v6" />
                </svg>
                {useBackendFallback ? 'Stop & Transcribe' : 'Pause'}
              </button>
            ) : voiceState === 'paused' ? (
              <button
                type="button"
                onClick={handleResume}
                className="flex-1 flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 active:scale-[0.98] text-[10px] font-bold text-white transition-all shadow-md"
                title="Resume recording"
              >
                <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                </svg>
                Resume
              </button>
            ) : null}

            {/* STOP & EDIT (Keep text in chat input) */}
            {(voiceState === 'listening' || voiceState === 'paused') && (
              <button
                type="button"
                onClick={handleKeepText}
                className="flex-1 flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-xl bg-amber-500/10 border border-amber-500/20 hover:bg-amber-500/25 active:scale-[0.98] text-[10px] font-bold text-amber-400 transition-all"
                title="Stop listening and keep text in chat box"
              >
                <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                </svg>
                {useBackendFallback ? 'Transcribe & Edit' : 'Keep text'}
              </button>
            )}

            {/* CANCEL */}
            {(voiceState === 'listening' || voiceState === 'paused') && (
              <button
                type="button"
                onClick={handleCancel}
                className="flex items-center justify-center p-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 active:scale-[0.98] text-zinc-400 hover:text-rose-400 transition-all border border-white/5"
                title="Cancel and clear text"
              >
                <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>
            )}

          </div>

        </div>
      )}

      {voiceError && voiceState === 'idle' && (
        <span className="absolute right-0 bottom-12 w-48 rounded-lg border border-rose-500/10 bg-rose-950/90 px-2.5 py-1.5 text-[9px] text-rose-300 shadow-xl backdrop-blur-md animate-fade-up z-50 text-center">
          {voiceError}
        </span>
      )}

      {/* Pulsing Mic Trigger Button */}
      <button
        type="button"
        onClick={voiceState === 'idle' ? startListening : handleKeepText}
        disabled={loading}
        className={`group relative flex h-10 w-10 items-center justify-center rounded-xl border transition-all duration-300 ${
          voiceState === 'listening'
            ? 'border-red-500/35 bg-red-500/20 text-red-400 shadow-[0_0_15px_rgba(239,68,68,0.3)] animate-pulse'
            : voiceState === 'paused'
            ? 'border-amber-500/35 bg-amber-500/20 text-amber-400 shadow-[0_0_15px_rgba(245,158,11,0.2)]'
            : voiceState === 'transcribing'
            ? 'border-blue-500/35 bg-blue-500/20 text-blue-400 shadow-[0_0_15px_rgba(59,130,246,0.3)]'
            : 'border-white/10 bg-zinc-800/40 text-zinc-300 hover:bg-zinc-800 hover:text-white shadow-inner'
        } ${loading ? 'cursor-not-allowed opacity-35' : ''}`}
        title={voiceState !== 'idle' ? 'Stop listening (Keep text)' : 'Speak voice command'}
      >
        <svg className="h-5 w-5 transition-transform duration-300 group-hover:scale-105" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
        </svg>
      </button>
    </div>
  );
}
