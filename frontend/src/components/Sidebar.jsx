import React, { useEffect, useMemo, useState } from 'react';
import { useChatStore } from '../context/chatStore';
import { ThemeToggle } from './ThemeToggle';

export function Sidebar({ isOpen, toggleSidebar, connected }) {
  const { sessions, sessionId, selectSession, createSession, deleteSession, renameSession } = useChatStore();

  const [editingSessionId, setEditingSessionId] = useState(null);
  const [editTitle, setEditTitle] = useState('');
  const [openMenuId, setOpenMenuId] = useState(null);
  const [searchTerm, setSearchTerm] = useState('');

  useEffect(() => {
    const closeMenu = () => setOpenMenuId(null);
    document.addEventListener('click', closeMenu);
    return () => document.removeEventListener('click', closeMenu);
  }, []);

  const handleCreateChat = async () => {
    try {
      await createSession();
    } catch (error) {
      console.error('Failed to create new session:', error);
    }
  };

  const handleStartRename = (session, event) => {
    event.stopPropagation();
    setEditingSessionId(session.session_id);
    setEditTitle(session.title || '');
    setOpenMenuId(null);
  };

  const handleSaveRename = async (id, event) => {
    if (event) event.stopPropagation();
    if (!editTitle.trim()) {
      setEditingSessionId(null);
      return;
    }

    try {
      await renameSession(id, editTitle.trim());
    } catch (error) {
      console.error(error);
    } finally {
      setEditingSessionId(null);
    }
  };

  const handleDeleteChat = async (id, event) => {
    event.stopPropagation();
    setOpenMenuId(null);

    if (window.confirm('Are you sure you want to delete this workspace?')) {
      try {
        await deleteSession(id);
      } catch (error) {
        console.error(error);
      }
    }
  };

  const sortedSessions = useMemo(
    () => [...sessions].sort((a, b) => new Date(b.updated_at || 0) - new Date(a.updated_at || 0)),
    [sessions]
  );

  const visibleSessions = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    return sortedSessions.filter((session) => {
      if (session.session_id === sessionId) return true;

      const isEmpty = (!session.title || session.title === 'New Chat') && 
                      !session.last_message && 
                      (!session.documents_count || session.documents_count === 0);
      if (isEmpty) return false;

      if (!query) return true;

      const haystack = [session.title, session.last_document_name, session.last_message]
        .filter(Boolean)
        .join(' ')
        .toLowerCase();
      return haystack.includes(query);
    });
  }, [sortedSessions, searchTerm, sessionId]);

  const renderSessionItem = (session) => {
    const isActive = session.session_id === sessionId;
    const isEditing = session.session_id === editingSessionId;
    const isMenuOpen = openMenuId === session.session_id;

    // Use requested premium ChatGPT format:
    // 📄 CLF-C02.pdf
    // ↳ AWS Certification
    const primaryName = session.last_document_name || 'Workspace';
    const subLabel = session.title || 'New Chat';

    return (
      <div
        key={session.session_id}
        onClick={() => !isEditing && selectSession(session.session_id)}
        className={`group relative flex cursor-pointer flex-col rounded-xl px-3 py-3 transition-all duration-300 border hover:scale-[1.01] hover:-translate-y-[0.5px] active:scale-[0.99] ${
          isActive
            ? 'border-blue-500/10 bg-blue-500/5 text-white shadow-xl shadow-blue-500/[0.02] backdrop-blur-md'
            : 'border-transparent text-zinc-400 hover:border-white/5 hover:bg-zinc-900/35 hover:text-zinc-200'
        }`}
      >
        <div className="flex min-w-0 items-center justify-between gap-2">
          <div className="min-w-0 flex-1">
            {isEditing ? (
              <input
                type="text"
                value={editTitle}
                onChange={(event) => setEditTitle(event.target.value)}
                onBlur={() => handleSaveRename(session.session_id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') handleSaveRename(session.session_id);
                  if (event.key === 'Escape') setEditingSessionId(null);
                }}
                autoFocus
                onClick={(event) => event.stopPropagation()}
                className="w-full rounded-lg border border-white/10 bg-zinc-950 px-2 py-1 text-xs text-white outline-none focus:border-blue-500/40"
              />
            ) : (
              <div className="flex min-w-0 flex-col text-left select-none">
                <span className="truncate text-xs font-medium text-zinc-200 flex items-center gap-1.5">
                  <span className="shrink-0 text-zinc-500 group-hover:text-blue-400 transition-colors">📄</span>
                  {primaryName}
                </span>
                <span className="mt-0.5 truncate text-[10px] text-zinc-500 pl-4 font-mono font-light leading-none">
                  ↳ {subLabel}
                </span>
              </div>
            )}
          </div>

          {!isEditing && (
            <div className="relative shrink-0" onClick={(event) => event.stopPropagation()}>
              <button
                onClick={(event) => {
                  event.stopPropagation();
                  setOpenMenuId(isMenuOpen ? null : session.session_id);
                }}
                className={`rounded-lg p-1 text-zinc-500 transition-opacity duration-200 hover:bg-white/5 hover:text-white ${
                  isMenuOpen ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
                }`}
                title="Options"
              >
                <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 5v.01M12 12v.01M12 19v.01M12 6a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2z" />
                </svg>
              </button>

              {isMenuOpen && (
                <div className="absolute right-0 top-6 z-50 w-36 overflow-hidden rounded-xl border border-white/5 bg-zinc-950 p-1 shadow-2xl animate-fade-up">
                  <button
                    onClick={(event) => handleStartRename(session, event)}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-zinc-300 hover:bg-white/5 hover:text-white transition"
                  >
                    Rename
                  </button>
                  <button
                    onClick={(event) => handleDeleteChat(session.session_id, event)}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-rose-400 hover:bg-rose-500/10 hover:text-rose-300 transition"
                  >
                    Delete
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <>
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-white/5 glass-sidebar transition-transform duration-300 cubic-bezier(0.16, 1, 0.3, 1) lg:translate-x-0 ${
          isOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Sidebar Header */}
        <div className="flex h-14 items-center justify-between border-b border-white/5 px-4 bg-zinc-950/20">
          <div className="flex min-w-0 items-center gap-2.5 select-none">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-zinc-800 text-zinc-200">
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
              </svg>
            </div>
            <div className="min-w-0 text-left">
              <div className="truncate text-[10px] uppercase tracking-[0.2em] font-semibold text-zinc-500">AI Assistant</div>
              <div className="truncate text-xs font-semibold text-zinc-200">Conversational</div>
            </div>
          </div>

          <button onClick={toggleSidebar} className="lg:hidden p-2 text-zinc-400 hover:text-white">
            <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Sidebar Controls */}
        <div className="space-y-3 px-4 py-4">
          <button
            onClick={handleCreateChat}
            className="flex h-10 w-full items-center justify-center gap-2 rounded-xl border border-white/5 bg-zinc-900/60 hover:bg-zinc-850 hover:border-blue-500/20 hover:text-white hover:shadow-[0_0_15px_rgba(59,130,246,0.15)] text-xs font-semibold text-zinc-200 shadow-md transition-all hover:scale-[1.01] active:scale-[0.99]"
          >
            <svg className="h-3.5 w-3.5 text-zinc-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 4v16m8-8H4" />
            </svg>
            New conversation
          </button>

          <label className="flex items-center gap-2.5 rounded-xl border border-white/5 bg-zinc-900/30 px-3 py-2 text-zinc-400 focus-within:border-blue-500/20 focus-within:bg-zinc-900/50 transition-all focus-within:shadow-[0_0_15px_rgba(59,130,246,0.05)]">
            <svg className="h-3.5 w-3.5 shrink-0 text-zinc-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-4.35-4.35m1.1-5.15a6.5 6.5 0 11-13 0 6.5 6.5 0 0113 0z" />
            </svg>
            <input
              type="text"
              value={searchTerm}
              onChange={(event) => setSearchTerm(event.target.value)}
              placeholder="Search history"
              className="w-full border-0 bg-transparent text-xs text-white placeholder:text-zinc-600 focus:outline-none"
            />
          </label>
        </div>

        {/* Sidebar List */}
        <div className="flex-1 overflow-y-auto px-2 space-y-1 scrollbar-thin">
          {visibleSessions.length === 0 ? (
            <div className="px-4 py-12 text-center text-xs text-zinc-600">
              No conversations found.
            </div>
          ) : (
            <div className="space-y-1">
              {visibleSessions.map((session) => renderSessionItem(session))}
            </div>
          )}
        </div>

        {/* Sidebar Profile Card */}
        <div className="border-t border-white/5 px-4 py-4 bg-zinc-950/10">
          <div className="flex items-center justify-between gap-3 rounded-xl border border-white/5 bg-zinc-900/20 px-3 py-2.5 text-xs text-zinc-300">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-500/10 text-[10px] font-semibold text-blue-400 ring-1 ring-blue-500/15">
                US
              </div>
              <div className="min-w-0 text-left">
                <div className="truncate font-medium text-zinc-200">User</div>
                <div className="text-[10px] text-zinc-500 font-mono">Workspace</div>
              </div>
            </div>
            <div
              className={`h-2 w-2 rounded-full ${connected ? 'bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.4)]' : 'bg-zinc-600'}`}
              title={connected ? 'Connected to gateway' : 'Offline'}
            />
          </div>
        </div>
      </aside>

      {isOpen && (
        <div onClick={toggleSidebar} className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs lg:hidden" />
      )}
    </>
  );
}
