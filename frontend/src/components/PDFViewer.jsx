import React, { useEffect, useRef, useState } from 'react';

// Setup PDFJS worker CDN URL
if (window.pdfjsLib) {
  window.pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.4.120/pdf.worker.min.js';
}

export function PDFViewer({ pdfUrl, initialPage = 1 }) {
  const [pdf, setPdf] = useState(null);
  const [numPages, setNumPages] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const [zoom, setZoom] = useState(1.15);
  const [loading, setLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [appliedSearchQuery, setAppliedSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [searchIndex, setSearchIndex] = useState(-1);
  const [searchStatus, setSearchStatus] = useState('');

  const [isPanning, setIsPanning] = useState(false);
  const [panStart, setPanStart] = useState({ x: 0, y: 0 });
  const [scrollStart, setScrollStart] = useState({ left: 0, top: 0 });

  const canvasRef = useRef(null);
  const containerRef = useRef(null);
  const renderTaskRef = useRef(null);

  const zoomRef = useRef(zoom);
  const touchStartDistRef = useRef(0);
  const touchStartZoomRef = useRef(1.15);

  useEffect(() => {
    zoomRef.current = zoom;
  }, [zoom]);

  // Handle touch panning, pinch-to-zoom, and wheel-to-zoom (Ctrl + scroll)
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let isTouchPanning = false;
    let touchPanStart = { x: 0, y: 0 };
    let touchScrollStart = { left: 0, top: 0 };

    const handleWheel = (e) => {
      if (e.ctrlKey) {
        e.preventDefault();
        const delta = -e.deltaY * 0.005;
        setZoom((z) => Math.min(3.0, Math.max(0.5, z + delta)));
      }
    };

    const handleTouchStart = (e) => {
      if (e.touches.length === 2) {
        isTouchPanning = false; // suspend panning when multi-touch zooming
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        touchStartDistRef.current = dist;
        touchStartZoomRef.current = zoomRef.current;
      } else if (e.touches.length === 1) {
        isTouchPanning = true;
        touchPanStart = { x: e.touches[0].clientX, y: e.touches[0].clientY };
        touchScrollStart = {
          left: container.scrollLeft,
          top: container.scrollTop
        };
      }
    };

    const handleTouchMove = (e) => {
      if (e.touches.length === 2 && touchStartDistRef.current > 0) {
        e.preventDefault();
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        const factor = dist / touchStartDistRef.current;
        const newZoom = touchStartZoomRef.current * factor;
        setZoom(Math.min(3.0, Math.max(0.5, newZoom)));
      } else if (e.touches.length === 1 && isTouchPanning) {
        // Prevent default browser rubber-banding/pull-to-refresh
        e.preventDefault();
        const dx = e.touches[0].clientX - touchPanStart.x;
        const dy = e.touches[0].clientY - touchPanStart.y;
        container.scrollLeft = touchScrollStart.left - dx;
        container.scrollTop = touchScrollStart.top - dy;
      }
    };

    const handleTouchEnd = () => {
      touchStartDistRef.current = 0;
      isTouchPanning = false;
    };

    container.addEventListener('wheel', handleWheel, { passive: false });
    container.addEventListener('touchstart', handleTouchStart, { passive: false });
    container.addEventListener('touchmove', handleTouchMove, { passive: false });
    container.addEventListener('touchend', handleTouchEnd);

    return () => {
      container.removeEventListener('wheel', handleWheel);
      container.removeEventListener('touchstart', handleTouchStart);
      container.removeEventListener('touchmove', handleTouchMove);
      container.removeEventListener('touchend', handleTouchEnd);
    };
  }, []);

  // Parse direct ArrayBuffer to prevent CORS sandbox issues in browsers
  useEffect(() => {
    if (!pdfUrl) return;

    let active = true;
    let loadedPdfInstance = null;

    async function loadPdf() {
      setLoading(true);
      setSearchQuery('');
      setAppliedSearchQuery('');
      setSearchResults([]);
      setSearchStatus('');
      try {
        const response = await fetch(pdfUrl);
        const buffer = await response.arrayBuffer();
        if (!active) return;

        const loadingTask = window.pdfjsLib.getDocument({ data: buffer });
        const loadedPdf = await loadingTask.promise;
        if (!active) {
          loadedPdf.destroy();
          return;
        }

        loadedPdfInstance = loadedPdf;
        setPdf(loadedPdf);
        setNumPages(loadedPdf.numPages);
        setCurrentPage(initialPage || 1);
      } catch (err) {
        console.error('Failed to parse PDF bytes:', err);
      } finally {
        if (active) setLoading(false);
      }
    }

    loadPdf();
    return () => {
      active = false;
      if (loadedPdfInstance) {
        loadedPdfInstance.destroy();
      }
    };
  }, [pdfUrl]);

  // Clean up PDF instances on pdf state change to prevent memory leaks
  useEffect(() => {
    return () => {
      if (pdf) {
        pdf.destroy().catch((err) => console.warn('Error destroying PDF instance:', err));
      }
    };
  }, [pdf]);

  // Reset search applied query if search input becomes empty
  useEffect(() => {
    if (!searchQuery.trim()) {
      setAppliedSearchQuery('');
      setSearchResults([]);
      setSearchStatus('');
      setSearchIndex(-1);
    }
  }, [searchQuery]);

  // Synchronize incoming initialPage triggers from citation card clicks
  useEffect(() => {
    if (initialPage && initialPage <= numPages && initialPage > 0) {
      setCurrentPage(Number(initialPage));
    }
  }, [initialPage, numPages]);

  // High performance Canvas rendering thread
  useEffect(() => {
    if (!pdf) return;

    let active = true;
    async function drawPage() {
      try {
        // Cancel any active drawing tasks to prevent canvas tearing
        if (renderTaskRef.current) {
          renderTaskRef.current.cancel();
        }

        const page = await pdf.getPage(currentPage);
        if (!active) return;

        const canvas = canvasRef.current;
        if (!canvas) return;

        const context = canvas.getContext('2d');
        const viewport = page.getViewport({ scale: zoom });

        canvas.width = viewport.width;
        canvas.height = viewport.height;

        const renderContext = {
          canvasContext: context,
          viewport: viewport,
        };

        const renderTask = page.render(renderContext);
        renderTaskRef.current = renderTask;

        await renderTask.promise;

        // Draw active search match highlights directly on the canvas (precise word-level)
        if (active && appliedSearchQuery.trim()) {
          const textContent = await page.getTextContent();
          const query = appliedSearchQuery.toLowerCase();
          context.fillStyle = 'rgba(250, 204, 21, 0.45)'; // bright premium highlight yellow
          
          for (const item of textContent.items) {
            if (item.str) {
              const strLower = item.str.toLowerCase();
              let startIndex = strLower.indexOf(query);
              while (startIndex !== -1) {
                const charWidth = item.width / item.str.length;
                const tx = item.transform;
                const height = Math.abs(tx[3] || tx[0] || 10);
                
                const left = tx[4] + startIndex * charWidth;
                const bottom = tx[5];
                const right = left + query.length * charWidth;
                const top = bottom + height;
                
                const [x1, y1, x2, y2] = viewport.convertToViewportRectangle([left, bottom, right, top]);
                
                const rx = Math.min(x1, x2);
                const ry = Math.min(y1, y2);
                const rw = Math.abs(x2 - x1);
                const rh = Math.abs(y2 - y1);
                
                context.fillRect(rx - 2, ry - 2, rw + 4, rh + 4);
                
                startIndex = strLower.indexOf(query, startIndex + query.length);
              }
            }
          }
        }
      } catch (err) {
        if (err.name !== 'RenderingCancelledException') {
          console.error('Canvas render error:', err);
        }
      }
    }

    drawPage();
    return () => {
      active = false;
      if (renderTaskRef.current) {
        renderTaskRef.current.cancel();
      }
    };
  }, [pdf, currentPage, zoom, appliedSearchQuery]);

  // Dynamic search index builder
  const handleSearch = async (e) => {
    e.preventDefault();
    if (!pdf || !searchQuery.trim()) return;

    setLoading(true);
    setSearchStatus('Searching...');
    setAppliedSearchQuery(searchQuery);
    const matches = [];

    try {
      for (let i = 1; i <= pdf.numPages; i++) {
        const page = await pdf.getPage(i);
        const textContent = await page.getTextContent();
        const text = textContent.items.map((item) => item.str).join(' ');
        if (text.toLowerCase().includes(searchQuery.toLowerCase())) {
          matches.push(i);
        }
      }

      setSearchResults(matches);
      if (matches.length > 0) {
        setSearchIndex(0);
        setCurrentPage(matches[0]);
        setSearchStatus(`${matches.length} found`);
      } else {
        setSearchIndex(-1);
        setSearchStatus('No matches');
      }
    } catch (err) {
      console.error('Search failed:', err);
      setSearchStatus('Error');
    } finally {
      setLoading(false);
    }
  };

  const nextSearchMatch = () => {
    if (searchResults.length === 0) return;
    const nextIdx = (searchIndex + 1) % searchResults.length;
    setSearchIndex(nextIdx);
    setCurrentPage(searchResults[nextIdx]);
  };

  const prevSearchMatch = () => {
    if (searchResults.length === 0) return;
    const prevIdx = (searchIndex - 1 + searchResults.length) % searchResults.length;
    setSearchIndex(prevIdx);
    setCurrentPage(searchResults[prevIdx]);
  };

  // Tactile Mouse Drag-to-Pan Handlers
  const handleMouseDown = (e) => {
    if (e.button !== 0) return; // Left mouse only
    setIsPanning(true);
    setPanStart({ x: e.clientX, y: e.clientY });
    if (containerRef.current) {
      setScrollStart({
        left: containerRef.current.scrollLeft,
        top: containerRef.current.scrollTop,
      });
    }
  };

  const handleMouseMove = (e) => {
    if (!isPanning || !containerRef.current) return;
    e.preventDefault();
    const dx = e.clientX - panStart.x;
    const dy = e.clientY - panStart.y;
    containerRef.current.scrollLeft = scrollStart.left - dx;
    containerRef.current.scrollTop = scrollStart.top - dy;
  };

  const handleMouseUp = () => {
    setIsPanning(false);
  };

  return (
    <div className="h-full w-full flex flex-col bg-[#0B0B0D] overflow-hidden text-zinc-300">
      
      {/* Search and Navigation Toolbar */}
      <div className="shrink-0 h-11 border-b border-white/5 bg-zinc-950/45 px-3 flex items-center justify-between gap-4 select-none">
        
        {/* Page Nav */}
        <div className="flex items-center gap-1">
          <button
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            disabled={currentPage === 1}
            className="p-1 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition disabled:opacity-20"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          
          <span className="text-[11px] text-zinc-400 font-mono">
            {currentPage} <span className="text-zinc-600">/</span> {numPages || '-'}
          </span>

          <button
            onClick={() => setCurrentPage((p) => Math.min(numPages, p + 1))}
            disabled={currentPage === numPages || numPages === 0}
            className="p-1 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition disabled:opacity-20"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M9 5l7 7-7 7" />
            </svg>
          </button>
        </div>

        {/* Search Input Bar */}
        <form onSubmit={handleSearch} className="flex items-center bg-zinc-900/40 border border-white/5 rounded-lg px-2 h-7 min-w-[160px] max-w-[220px]">
          <input
            type="text"
            placeholder="Search inside PDF..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full bg-transparent border-none text-[11px] text-white focus:outline-none placeholder:text-zinc-600"
          />
          {searchStatus && (
            <span className="text-[9px] text-zinc-500 shrink-0 pr-1">{searchStatus}</span>
          )}
          {searchResults.length > 0 && (
            <div className="flex items-center gap-0.5 border-l border-white/5 pl-1.5 shrink-0">
              <button
                type="button"
                onClick={prevSearchMatch}
                className="text-zinc-500 hover:text-white"
              >
                ▲
              </button>
              <button
                type="button"
                onClick={nextSearchMatch}
                className="text-zinc-500 hover:text-white"
              >
                ▼
              </button>
            </div>
          )}
        </form>

        {/* Pinch-to-zoom indicator tip */}
        <div className="hidden sm:flex items-center gap-1.5 text-[9px] uppercase tracking-wider font-semibold text-zinc-500 font-mono select-none bg-zinc-900/40 px-2.5 py-1 rounded-lg border border-white/5">
          <span>Pinch / Ctrl + Scroll to Zoom</span>
        </div>
      </div>

      {/* Main Workspace split */}
      <div className="flex-1 flex overflow-hidden min-h-0 relative">
        
        {/* Left Thumbnails Floating Transparent Dock */}
        <div className="absolute left-3 top-3 bottom-3 w-10 bg-zinc-950/60 backdrop-blur-md border border-white/10 rounded-xl flex flex-col py-3 gap-1.5 overflow-y-auto shrink-0 scrollbar-none select-none z-10 shadow-xl">
          {Array.from({ length: numPages }, (_, index) => {
            const pageNum = index + 1;
            const isPageActive = currentPage === pageNum;
            const isMatch = searchResults.includes(pageNum);

            return (
              <button
                key={pageNum}
                onClick={() => setCurrentPage(pageNum)}
                className={`flex flex-col items-center justify-center h-7 w-7 rounded-lg mx-auto text-[10px] font-mono font-medium transition ${
                  isPageActive
                    ? 'bg-blue-600 text-white font-semibold shadow-md shadow-blue-500/25'
                    : isMatch
                    ? 'border border-amber-500/40 bg-amber-500/10 text-amber-400'
                    : 'text-zinc-400 hover:bg-white/10 hover:text-white'
                }`}
              >
                <span>{pageNum}</span>
              </button>
            );
          })}
        </div>

        {/* Center Active Page rendering canvas */}
        <div
          ref={containerRef}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseLeave={handleMouseUp}
          className={`flex-1 overflow-auto pt-6 pb-6 pr-6 pl-16 flex justify-center items-start ${
            isPanning ? 'cursor-grabbing' : 'cursor-grab'
          } select-none bg-[#121215]`}
        >
          {loading && !pdf ? (
            <div className="h-full flex items-center justify-center">
              <div className="h-7 w-7 rounded-full border-2 border-zinc-800 border-t-blue-500 animate-spin" />
            </div>
          ) : (
            <div className="shadow-2xl border border-white/5 rounded-lg bg-zinc-950 overflow-hidden shrink-0">
              <canvas ref={canvasRef} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
