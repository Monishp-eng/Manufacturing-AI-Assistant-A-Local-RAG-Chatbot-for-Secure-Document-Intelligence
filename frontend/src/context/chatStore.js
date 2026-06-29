import { create } from 'zustand';
import { 
  createSession as apiCreateSession, 
  getSessions as apiGetSessions, 
  getSession as apiGetSession, 
  deleteSession as apiDeleteSession, 
  renameSession as apiRenameSession,
  getDocumentFileUrl,
  toApiUrl,
} from '../api';

function normalizeDocumentFileUrl(value, documentId) {
  if (!documentId) return value || null;
  if (!value) return getDocumentFileUrl(documentId);
  if (value.startsWith('http://') || value.startsWith('https://')) return value;
  return toApiUrl(value);
}

const storageKey = 'manufacturing-rag-session-id';

export const useChatStore = create((set, get) => ({
  sessions: [],
  sessionId: null,
  messages: [],
  documents: [],
  loading: false,
  error: null,
  voiceModeEnabled: false,
  previewPdfUrl: null,
  previewPdfName: null,
  isPdfOpen: false,
  isTtsSpeaking: false,

  toggleVoiceMode: () => set((state) => ({ voiceModeEnabled: !state.voiceModeEnabled })),
  setPreviewPdf: (url, name, open = true) => set({ previewPdfUrl: url, previewPdfName: name, isPdfOpen: open }),
  closePdf: () => set({ isPdfOpen: false }),
  togglePdf: () => set((state) => ({ isPdfOpen: !state.isPdfOpen })),
  setIsTtsSpeaking: (speaking) => set({ isTtsSpeaking: speaking }),

  // Initialize and select the active session
  initializeSession: async (sessionId) => {
    if (!sessionId) return;
    set({ sessionId });
    localStorage.setItem(storageKey, sessionId);
    await get().selectSession(sessionId);
  },

  // Fetch all sessions in history
  loadSessions: async () => {
    try {
      const data = await apiGetSessions();
      set({ sessions: data || [] });
    } catch (err) {
      console.error('Failed to load sessions:', err);
      set({ error: err.message || 'Unable to retrieve chat history.' });
    }
  },

  // Select a session and load its messages and documents
  selectSession: async (sessionId) => {
    if (!sessionId) return;
    
    set({ sessionId, loading: true, error: null });
    try {
      const sessionData = await apiGetSession(sessionId);
      if (sessionData) {
        const normalizedMessages = (sessionData.messages || []).map((message, index) => ({
          ...message,
          id: message.id || `${sessionId}-${index}-${message.timestamp || message.role}`,
        }));

        set({ 
          messages: normalizedMessages,
          documents: (sessionData.documents || []).map(doc => ({
            id: doc.document_id,
            name: doc.filename,
            pages: doc.pages,
            chunks: doc.chunks_created || 0,
            uploadTime: doc.upload_date,
            fileUrl: normalizeDocumentFileUrl(doc.file_url, doc.document_id),
            storedFilename: doc.stored_filename || null,
          }))
        });
        localStorage.setItem(storageKey, sessionId);
      }
    } catch (err) {
      console.error('Failed to load session details:', err);
      set({ error: `Could not retrieve session details: ${err.message}` });

      // Self-Healing Session Recovery: If backend reports session not found, wipe the stale ID and generate a fresh one
      if (
        err.message?.includes('404') || 
        err.message?.includes('not found') || 
        err.message?.includes('Session not found')
      ) {
        localStorage.removeItem(storageKey);
        set({ sessionId: null, messages: [], documents: [] });
        setTimeout(async () => {
          try {
            await get().createSession();
          } catch (createErr) {
            console.error('Failed to auto-recover session:', createErr);
          }
        }, 150);
      }
    } finally {
      set({ loading: false });
    }
  },

  // Create a brand new session and select it
  createSession: async () => {
    set({ loading: true, error: null });
    try {
      const newSession = await apiCreateSession();
      if (newSession && newSession.session_id) {
        const id = newSession.session_id;
        set({ sessionId: id });
        localStorage.setItem(storageKey, id);
        
        // Reload history lists
        await get().loadSessions();
        // Select the new session
        await get().selectSession(id);
        return id;
      }
    } catch (err) {
      console.error('Failed to create new session:', err);
      set({ error: `Failed to create session: ${err.message}` });
    } finally {
      set({ loading: false });
    }
  },

  // Delete a session and redirect focus
  deleteSession: async (sessionIdToDelete) => {
    set({ error: null });
    try {
      await apiDeleteSession(sessionIdToDelete);
      
      // Refresh session list
      await get().loadSessions();
      
      const currentActive = get().sessionId;
      // If we deleted the active session, switch to another or create a new one
      if (currentActive === sessionIdToDelete) {
        const remaining = get().sessions;
        if (remaining && remaining.length > 0) {
          const nextSessionId = remaining[0].session_id;
          await get().selectSession(nextSessionId);
        } else {
          // No sessions left, create a fresh one
          await get().createSession();
        }
      }
    } catch (err) {
      console.error('Failed to delete session:', err);
      set({ error: `Failed to delete session: ${err.message}` });
    }
  },

  // Rename a session
  renameSession: async (sessionIdToRename, newTitle) => {
    set({ error: null });
    try {
      await apiRenameSession(sessionIdToRename, newTitle);
      await get().loadSessions();
      
      // Update locally if it's the active one (though loadSessions will trigger sidebar update)
      const currentActive = get().sessionId;
      if (currentActive === sessionIdToRename) {
        // Just reload session details to be safe
        await get().selectSession(sessionIdToRename);
      }
    } catch (err) {
      console.error('Failed to rename session:', err);
      set({ error: `Failed to rename chat: ${err.message}` });
    }
  },

  // Add message to active stream
  addMessage: (message) =>
    set((state) => ({
      messages: [
        ...state.messages,
        {
          ...message,
          id: message.id || `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
        },
      ],
    })),

  // Update an existing message in active stream
  updateMessage: (id, updates) =>
    set((state) => ({
      messages: state.messages.map((msg) =>
        msg.id === id ? { ...msg, ...updates } : msg
      ),
    })),

  // Clear messages
  clearMessages: () => set({ messages: [] }),

  // Set loading
  setLoading: (loading) => set({ loading }),

  // Set error
  setError: (error) => set({ error }),

  // Add document
  addDocument: (doc) =>
    set((state) => ({
      documents: [...state.documents, doc],
    })),

  // Clear documents
  clearDocuments: () => set({ documents: [] }),

  // Reset store
  reset: () =>
    set({
      sessions: [],
      sessionId: null,
      messages: [],
      documents: [],
      loading: false,
      error: null,
    }),
}));
