import React, { useEffect, useRef, useState, useCallback } from 'react';

// Setup PDFJS worker CDN URL
if (window.pdfjsLib) {
  window.pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.4.120/pdf.worker.min.js';
}

// Virtualized PDF Page component
const PDFPage = React.memo(({ pageNum, pdf, zoom, rotation, onVisible, appliedSearchQuery, scrollToPage }) => {
  const containerRef = useRef(null);
  const canvasRef = useRef(null);
  const textLayerRef = useRef(null);
  const annotationLayerRef = useRef(null);
  const renderTaskRef = useRef(null);
  const textLayerTaskRef = useRef(null);

  const [isVisible, setIsVisible] = useState(false);
  const [pageWidth, setPageWidth] = useState(612); // Default US Letter width
  const [pageHeight, setPageHeight] = useState(792); // Default US Letter height
  const [isRendered, setIsRendered] = useState(false);

  // Setup Intersection Observer to lazy load pages
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            setIsVisible(true);
            onVisible(pageNum);
          } else {
            setIsVisible(false);
          }
        });
      },
      {
        root: null, 
        rootMargin: '600px', // Pre-render 600px ahead
        threshold: 0.1,
      }
    );

    if (containerRef.current) {
      observer.observe(containerRef.current);
    }

    return () => observer.disconnect();
  }, [pageNum, onVisible]);

  // Load page dimensions once
  useEffect(() => {
    let active = true;
    async function getDimensions() {
      try {
        const page = await pdf.getPage(pageNum);
        const viewport = page.getViewport({ scale: 1 });
        if (active) {
          setPageWidth(viewport.width);
          setPageHeight(viewport.height);
        }
      } catch (err) {
        console.error(`Error loading page ${pageNum} dimensions:`, err);
      }
    }
    getDimensions();
    return () => {
      active = false;
    };
  }, [pdf, pageNum]);

  // Swap dimensions on landscape rotation
  const isLandscape = rotation === 90 || rotation === 270;
  const scaleWidth = (isLandscape ? pageHeight : pageWidth) * zoom;
  const scaleHeight = (isLandscape ? pageWidth : pageHeight) * zoom;

  // Render canvas, textLayer, and annotationLayer
  useEffect(() => {
    if (!isVisible || !pdf) return;

    let active = true;

    async function renderPage() {
      try {
        if (renderTaskRef.current) {
          renderTaskRef.current.cancel();
        }
        if (textLayerTaskRef.current) {
          textLayerTaskRef.current.cancel();
        }

        const page = await pdf.getPage(pageNum);
        if (!active) return;

        const canvas = canvasRef.current;
        const textLayerDiv = textLayerRef.current;
        const annotationLayerDiv = annotationLayerRef.current;
        if (!canvas || !textLayerDiv || !annotationLayerDiv) return;

        const context = canvas.getContext('2d');
        const dpr = window.devicePixelRatio || 1;
        const viewport = page.getPageViewport ? 
          page.getPageViewport({ scale: zoom * dpr, rotation }) : 
          page.getViewport({ scale: zoom * dpr, rotation });
        
        const cssViewport = page.getPageViewport ? 
          page.getPageViewport({ scale: zoom, rotation }) : 
          page.getViewport({ scale: zoom, rotation });

        canvas.width = viewport.width;
        canvas.height = viewport.height;
        canvas.style.width = `${viewport.width / dpr}px`;
        canvas.style.height = `${viewport.height / dpr}px`;

        // 1. Draw page vector content
        const renderContext = {
          canvasContext: context,
          viewport: viewport,
        };
        const renderTask = page.render(renderContext);
        renderTaskRef.current = renderTask;
        await renderTask.promise;

        if (!active) return;
        setIsRendered(true);

        // 2. Draw active search highlights directly on canvas
        if (appliedSearchQuery && appliedSearchQuery.trim()) {
          const textContent = await page.getTextContent();
          const query = appliedSearchQuery.toLowerCase();
          context.save();
          context.scale(dpr, dpr);
          context.fillStyle = 'rgba(250, 204, 21, 0.45)'; // yellow highlight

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
                
                const [x1, y1, x2, y2] = cssViewport.convertToViewportRectangle([left, bottom, right, top]);
                
                const rx = Math.min(x1, x2);
                const ry = Math.min(y1, y2);
                const rw = Math.abs(x2 - x1);
                const rh = Math.abs(y2 - y1);
                
                context.fillRect(rx - 1, ry - 1, rw + 2, rh + 2);
                startIndex = strLower.indexOf(query, startIndex + query.length);
              }
            }
          }
          context.restore();
        }

        // 3. Render HTML Text Layer
        textLayerDiv.innerHTML = '';
        const textContent = await page.getTextContent();
        if (!active) return;

        if (window.pdfjsLib.TextLayer) {
          const textLayer = new window.pdfjsLib.TextLayer({
            container: textLayerDiv,
            textContentSource: textContent,
            viewport: cssViewport,
          });
          textLayerTaskRef.current = textLayer;
          await textLayer.render();
        } else if (window.pdfjsLib.renderTextLayer) {
          const textLayerTask = window.pdfjsLib.renderTextLayer({
            textContent: textContent,
            container: textLayerDiv,
            viewport: cssViewport,
            textDivs: []
          });
          textLayerTaskRef.current = textLayerTask;
          await textLayerTask.promise;
        }

        if (!active) return;

        // 4. Render HTML Annotation Layer
        annotationLayerDiv.innerHTML = '';
        const annotations = await page.getAnnotations({ intent: 'display' });
        if (!active) return;

        if (annotations.length > 0 && window.pdfjsLib.AnnotationLayer) {
          const pdfAnnotationLayer = new window.pdfjsLib.AnnotationLayer({
            div: annotationLayerDiv,
            page: page,
            viewport: cssViewport.clone({ dontFlip: true }),
          });

          await pdfAnnotationLayer.render({
            annotations: annotations,
            viewport: cssViewport.clone({ dontFlip: true }),
            linkService: {
              navigateTo: (dest) => {
                if (typeof dest === 'object' && dest !== null) {
                  pdf.getPageIndex(dest).then((idx) => {
                    scrollToPage(idx + 1);
                  }).catch(() => {});
                } else if (typeof dest === 'string') {
                  const pageNum = parseInt(dest);
                  if (!isNaN(pageNum)) {
                    scrollToPage(pageNum);
                  }
                }
              },
              getDestinationHash: (dest) => '#',
              getAnchorUrl: (hash) => '#',
              setHash: (hash) => {},
              executeNamedAction: (action) => {},
            },
          });
        }

      } catch (err) {
        if (err.name !== 'RenderingCancelledException') {
          console.error(`Page ${pageNum} render error:`, err);
        }
      }
    }

    renderPage();

    return () => {
      active = false;
      if (renderTaskRef.current) {
        renderTaskRef.current.cancel();
      }
      if (textLayerTaskRef.current) {
        textLayerTaskRef.current.cancel();
      }
      setIsRendered(false);
    };
  }, [pdf, pageNum, zoom, rotation, isVisible, appliedSearchQuery, scrollToPage]);

  return (
    <div
      ref={containerRef}
      id={`pdf-page-${pageNum}`}
      style={{
        width: `${scaleWidth}px`,
        height: `${scaleHeight}px`,
      }}
      className="relative shadow-2xl border border-white/5 bg-zinc-950 rounded-2xl shrink-0 mb-8 mx-auto select-text overflow-hidden"
    >
      {isVisible ? (
        <>
          <canvas ref={canvasRef} className="absolute inset-0 z-0 select-none pointer-events-none" />
          
          <div
            ref={textLayerRef}
            className="textLayer absolute inset-0 z-10 select-text overflow-hidden"
            style={{
              width: `${scaleWidth}px`,
              height: `${scaleHeight}px`,
            }}
          />

          <div
            ref={annotationLayerRef}
            className="annotationLayer absolute inset-0 z-20 overflow-hidden"
            style={{
              width: `${scaleWidth}px`,
              height: `${scaleHeight}px`,
            }}
          />
        </>
      ) : (
        // Elegant skeleton page placeholder
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-zinc-900/10 text-zinc-500 text-xs gap-3">
          <div className="h-6 w-6 rounded-full border-2 border-zinc-800 border-t-zinc-400 animate-spin" />
          <span className="font-mono opacity-80">Loading Page {pageNum}...</span>
        </div>
      )}
    </div>
  );
});

export function PDFViewer({ pdfUrl, initialPage = 1 }) {
  const [pdf, setPdf] = useState(null);
  const [numPages, setNumPages] = useState(0);
  const [currentPage, setCurrentPage] = useState(1);
  const [inputPage, setInputPage] = useState('1');
  const [zoom, setZoom] = useState(1.15);
  const [rotation, setRotation] = useState(0);
  const [loading, setLoading] = useState(false);
  
  // Search
  const [searchQuery, setSearchQuery] = useState('');
  const [appliedSearchQuery, setAppliedSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]); // List of matches with text snippets
  const [searchIndex, setSearchIndex] = useState(-1);
  const [searchStatus, setSearchStatus] = useState('');
  const [showSearchPanel, setShowSearchPanel] = useState(false);

  // States for custom UI dropdowns
  const [showZoomDropdown, setShowZoomDropdown] = useState(false);

  const containerRef = useRef(null);
  const zoomRef = useRef(zoom);
  const touchStartDistRef = useRef(0);
  const touchStartZoomRef = useRef(1.15);
  const touchStartMidRef = useRef({ x: 0, y: 0 });
  const touchStartScrollRef = useRef({ left: 0, top: 0 });
  const isSelfScrollingRef = useRef(false);
  const scrollTimeoutRef = useRef(null);
  const lastZoomRef = useRef(zoom);

  useEffect(() => {
    zoomRef.current = zoom;
  }, [zoom]);

  useEffect(() => {
    setInputPage(String(currentPage));
  }, [currentPage]);

  // Touch and wheel zoom optimizations
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const handleWheel = (e) => {
      if (e.ctrlKey) {
        e.preventDefault();
        const delta = -e.deltaY * 0.005;
        setZoom((z) => Math.min(3.0, Math.max(0.5, z + delta)));
      }
    };

    let hasWheel = false;

    const addWheelListener = () => {
      if (!hasWheel) {
        container.addEventListener('wheel', handleWheel, { passive: false });
        hasWheel = true;
      }
    };

    const removeWheelListener = () => {
      if (hasWheel) {
        container.removeEventListener('wheel', handleWheel);
        hasWheel = false;
      }
    };

    const handleKeyDown = (e) => {
      if (e.key === 'Control' || e.ctrlKey) {
        addWheelListener();
      }
    };

    const handleKeyUp = (e) => {
      if (e.key === 'Control') {
        removeWheelListener();
      }
    };

    const handleTouchStart = (e) => {
      if (e.touches.length === 2) {
        e.preventDefault(); // Stop native page pinch zoom from initiating
        addWheelListener();
        
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        touchStartDistRef.current = dist;
        touchStartZoomRef.current = zoomRef.current;

        const midX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
        const midY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
        touchStartMidRef.current = { x: midX, y: midY };

        touchStartScrollRef.current = {
          left: container.scrollLeft,
          top: container.scrollTop
        };
      }
    };

    const handleTouchMove = (e) => {
      if (e.touches.length === 2 && touchStartDistRef.current > 0) {
        e.preventDefault(); // Stop native page pinch zoom

        // Handle panning
        const midX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
        const midY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
        const dx = midX - touchStartMidRef.current.x;
        const dy = midY - touchStartMidRef.current.y;

        container.scrollLeft = touchStartScrollRef.current.left - dx;
        container.scrollTop = touchStartScrollRef.current.top - dy;

        // Handle zooming
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        const distDiff = Math.abs(dist - touchStartDistRef.current);
        
        if (distDiff > 8) {
          const factor = dist / touchStartDistRef.current;
          const newZoom = touchStartZoomRef.current * factor;
          setZoom(Math.min(3.0, Math.max(0.5, newZoom)));
        }
      }
    };

    const handleTouchEnd = () => {
      touchStartDistRef.current = 0;
      removeWheelListener();
    };

    const handleGestureStart = (e) => {
      e.preventDefault(); // Lock iOS page scaling
    };

    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    container.addEventListener('touchstart', handleTouchStart, { passive: false });
    container.addEventListener('touchmove', handleTouchMove, { passive: false });
    container.addEventListener('touchend', handleTouchEnd);
    document.addEventListener('gesturestart', handleGestureStart, { passive: false });

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
      container.removeEventListener('touchstart', handleTouchStart);
      container.removeEventListener('touchmove', handleTouchMove);
      container.removeEventListener('touchend', handleTouchEnd);
      document.removeEventListener('gesturestart', handleGestureStart);
      removeWheelListener();
    };
  }, []);

  // Fetch document bytes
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
      setRotation(0);
      setShowSearchPanel(false);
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
        
        // Calculate and set initial auto-fit zoom based on container width
        try {
          const firstPage = await loadedPdf.getPage(1);
          const viewport = firstPage.getViewport({ scale: 1 });
          const containerWidth = containerRef.current ? containerRef.current.clientWidth - 48 : 600;
          const initialZoom = Math.min(1.8, Math.max(0.4, containerWidth / viewport.width));
          setZoom(initialZoom);
        } catch (e) {
          console.warn('Error setting initial zoom:', e);
        }

        setTimeout(() => {
          if (active) {
            scrollToPage(initialPage || 1, true);
          }
        }, 120);
      } catch (err) {
        console.error('Failed to load PDF bytes:', err);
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

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (pdf) {
        pdf.destroy().catch((err) => console.warn('Error destroying PDF:', err));
      }
    };
  }, [pdf]);

  // Reset search on clear
  useEffect(() => {
    if (!searchQuery.trim()) {
      setAppliedSearchQuery('');
      setSearchResults([]);
      setSearchStatus('');
      setSearchIndex(-1);
      setShowSearchPanel(false);
    }
  }, [searchQuery]);

  // Handle citation clicks
  useEffect(() => {
    if (initialPage && initialPage <= numPages && initialPage > 0) {
      scrollToPage(Number(initialPage));
    }
  }, [initialPage, numPages]);

  // Scroll to page helper
  const scrollToPage = useCallback((pageNum, instant = false) => {
    const pageElement = document.getElementById(`pdf-page-${pageNum}`);
    if (pageElement && containerRef.current) {
      if (scrollTimeoutRef.current) {
        clearTimeout(scrollTimeoutRef.current);
      }
      isSelfScrollingRef.current = true;
      pageElement.scrollIntoView({ 
        behavior: instant ? 'auto' : 'smooth', 
        block: 'start' 
      });
      setCurrentPage(pageNum);
      
      scrollTimeoutRef.current = setTimeout(() => {
        isSelfScrollingRef.current = false;
      }, instant ? 100 : 800);
    }
  }, []);

  const handlePageVisible = useCallback((pageNum) => {
    if (!isSelfScrollingRef.current) {
      setCurrentPage(pageNum);
    }
  }, []);

  // Zoom scroll anchoring
  useEffect(() => {
    if (pdf && zoom !== lastZoomRef.current) {
      lastZoomRef.current = zoom;
      scrollToPage(currentPage, true);
    }
  }, [zoom, pdf, currentPage, scrollToPage]);

  // Page input handlers
  const handlePageInputChange = (e) => {
    setInputPage(e.target.value);
  };

  const handlePageInputKeyDown = (e) => {
    if (e.key === 'Enter') {
      const pageNum = parseInt(inputPage);
      if (!isNaN(pageNum) && pageNum >= 1 && pageNum <= numPages) {
        scrollToPage(pageNum);
      } else {
        setInputPage(String(currentPage));
      }
    }
  };

  const handlePageInputBlur = () => {
    setInputPage(String(currentPage));
  };

  // Search indexing with snippet extracts
  const handleSearch = async (e) => {
    e.preventDefault();
    if (!pdf || !searchQuery.trim()) return;

    setLoading(true);
    setSearchStatus('Searching...');
    setAppliedSearchQuery(searchQuery);
    const matches = [];

    try {
      const queryLower = searchQuery.toLowerCase();
      for (let i = 1; i <= pdf.numPages; i++) {
        const page = await pdf.getPage(i);
        const textContent = await page.getTextContent();
        const text = textContent.items.map((item) => item.str).join(' ');
        
        const idx = text.toLowerCase().indexOf(queryLower);
        if (idx !== -1) {
          // Generate context snippet around match
          const start = Math.max(0, idx - 30);
          const end = Math.min(text.length, idx + searchQuery.length + 50);
          const snippet = (start > 0 ? '...' : '') + text.substring(start, end).trim() + (end < text.length ? '...' : '');
          
          matches.push({
            pageNum: i,
            snippet
          });
        }
      }

      setSearchResults(matches);
      if (matches.length > 0) {
        setSearchIndex(0);
        scrollToPage(matches[0].pageNum);
        setSearchStatus(`${matches.length} matches`);
        setShowSearchPanel(true); // Open the results drawer
      } else {
        setSearchIndex(-1);
        setSearchStatus('No matches');
        setShowSearchPanel(false);
      }
    } catch (err) {
      console.error('Search failed:', err);
      setSearchStatus('Error');
    } finally {
      setLoading(false);
    }
  };

  const jumpToMatch = (idx) => {
    setSearchIndex(idx);
    scrollToPage(searchResults[idx].pageNum);
  };

  // Sizing adjusters
  const handleFitToWidth = async () => {
    if (!pdf || !containerRef.current) return;
    try {
      const firstPage = await pdf.getPage(1);
      const viewport = firstPage.getViewport({ scale: 1, rotation });
      const containerWidth = containerRef.current.clientWidth - 48; // padding offset
      const fitZoom = Math.min(3.0, Math.max(0.5, containerWidth / viewport.width));
      setZoom(fitZoom);
      setShowZoomDropdown(false);
    } catch (err) {
      console.error('Fit width error:', err);
    }
  };

  const handleFitToPage = () => {
    setZoom(1.15);
    setShowZoomDropdown(false);
  };

  const handleDownload = () => {
    if (!pdfUrl) return;
    const a = document.createElement('a');
    a.href = pdfUrl;
    a.download = pdfUrl.split('/').pop() || 'document.pdf';
    a.click();
  };

  const handlePrint = () => {
    if (!pdfUrl) return;
    const printWindow = window.open(pdfUrl, '_blank');
    if (printWindow) {
      printWindow.onload = () => {
        printWindow.print();
      };
    }
  };

  return (
    <div className="h-full w-full flex flex-col bg-[#070708] overflow-hidden text-zinc-300 relative select-none">
      
      {/* Redesigned Premium Responsive Stacking Toolbar */}
      <div className="shrink-0 min-h-14 border-b border-white/5 bg-zinc-950/70 backdrop-blur-md px-4 py-2 flex flex-wrap items-center justify-between gap-3 z-20 shadow-md">
        
        {/* Group A: Page controls */}
        <div className="flex items-center gap-1">
          <button
            onClick={() => scrollToPage(Math.max(1, currentPage - 1))}
            disabled={currentPage === 1}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition disabled:opacity-25"
            title="Previous Page"
          >
            <svg className="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          
          <div className="flex items-center gap-1.5 px-1.5">
            <input
              type="text"
              value={inputPage}
              onChange={handlePageInputChange}
              onKeyDown={handlePageInputKeyDown}
              onBlur={handlePageInputBlur}
              className="w-12 bg-zinc-900 border border-white/5 hover:border-zinc-700 focus:border-blue-500/50 rounded-xl text-center text-xs font-mono py-1 text-white focus:outline-none transition shadow-inner font-semibold"
              title="Type page number and press Enter"
            />
            <span className="text-xs text-zinc-500 font-mono font-medium">/ {numPages || '-'}</span>
          </div>

          <button
            onClick={() => scrollToPage(Math.min(numPages, currentPage + 1))}
            disabled={currentPage === numPages || numPages === 0}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition disabled:opacity-25"
            title="Next Page"
          >
            <svg className="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M9 5l7 7-7 7" />
            </svg>
          </button>
        </div>

        {/* Group B: Zoom and Fit Dropdown Controls */}
        <div className="flex items-center gap-1.5 relative">
          <button
            onClick={() => setZoom((z) => Math.max(0.5, z - 0.15))}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition"
            title="Zoom Out"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M20 12H4" />
            </svg>
          </button>
          
          {/* Zoom Selector Dropdown Trigger */}
          <div className="relative">
            <button
              onClick={() => setShowZoomDropdown(!showZoomDropdown)}
              className="px-3 py-1.5 rounded-xl border border-white/5 bg-zinc-900/60 hover:bg-zinc-800 text-xs font-mono font-semibold text-zinc-200 transition flex items-center gap-1.5"
              title="Zoom Presets"
            >
              <span>{Math.round(zoom * 100)}%</span>
              <svg className={`h-3 w-3 text-zinc-500 transition-transform ${showZoomDropdown ? 'rotate-180' : ''}`} fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            {/* Presets dropdown overlay */}
            {showZoomDropdown && (
              <>
                <div className="fixed inset-0 z-30" onClick={() => setShowZoomDropdown(false)} />
                <div className="absolute top-9 left-1/2 -translate-x-1/2 z-40 w-32 rounded-xl border border-white/10 bg-zinc-900/95 backdrop-blur-xl p-1.5 shadow-2xl animate-fade-up">
                  {[0.5, 0.75, 1.0, 1.25, 1.5, 2.0].map((val) => (
                    <button
                      key={val}
                      onClick={() => {
                        setZoom(val);
                        setShowZoomDropdown(false);
                      }}
                      className={`w-full px-3 py-1.5 rounded-lg text-left text-xs font-mono font-medium hover:bg-white/5 transition ${
                        Math.abs(zoom - val) < 0.05 ? 'text-blue-400 bg-blue-500/10' : 'text-zinc-300'
                      }`}
                    >
                      {Math.round(val * 100)}%
                    </button>
                  ))}
                  <div className="h-[1px] bg-white/5 my-1" />
                  <button
                    onClick={handleFitToWidth}
                    className="w-full px-3 py-1.5 rounded-lg text-left text-xs font-semibold text-zinc-400 hover:bg-white/5 hover:text-white transition"
                  >
                    Fit Width
                  </button>
                  <button
                    onClick={handleFitToPage}
                    className="w-full px-3 py-1.5 rounded-lg text-left text-xs font-semibold text-zinc-400 hover:bg-white/5 hover:text-white transition"
                  >
                    Fit Page
                  </button>
                </div>
              </>
            )}
          </div>

          <button
            onClick={() => setZoom((z) => Math.min(3.0, z + 0.15))}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition"
            title="Zoom In"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 4v16m8-8H4" />
            </svg>
          </button>
        </div>

        {/* Group C: Search & Operations */}
        <div className="flex items-center gap-2">
          {/* Dynamic Search Box */}
          <form onSubmit={handleSearch} className="flex items-center bg-zinc-900 border border-white/5 focus-within:border-zinc-700 rounded-xl px-2.5 h-9 min-w-[150px] max-w-[200px] transition-all">
            <svg className="h-3.5 w-3.5 text-zinc-500 shrink-0 mr-1.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
            <input
              type="text"
              placeholder="Find text..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full bg-transparent border-none text-xs text-white focus:outline-none placeholder:text-zinc-600 font-medium"
            />
            {searchStatus && (
              <span className="text-[9px] text-zinc-500 shrink-0 font-mono font-medium pl-1">{searchStatus}</span>
            )}
          </form>

          {/* Toggle search drawer panel */}
          {searchResults.length > 0 && (
            <button
              onClick={() => setShowSearchPanel(!showSearchPanel)}
              className={`p-2 rounded-xl border transition ${
                showSearchPanel ? 'border-blue-500/20 bg-blue-500/10 text-blue-400' : 'border-white/5 text-zinc-400 hover:text-white hover:bg-white/5'
              }`}
              title="Toggle Search Results Panel"
            >
              <svg className="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h7" />
              </svg>
            </button>
          )}

          <div className="w-[1px] h-4 bg-white/5 mx-1" />

          {/* Rotations */}
          <button
            onClick={() => setRotation((r) => (r - 90 + 360) % 360)}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition"
            title="Rotate Left"
          >
            <svg className="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12.066 11.2a1 1 0 000 1.6l5.334 4A1 1 0 0019 16V8a1 1 0 00-1.6-.8l-5.334 4z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 12a8 8 0 018-8v4" />
            </svg>
          </button>
          <button
            onClick={() => setRotation((r) => (r + 90) % 360)}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition"
            title="Rotate Right"
          >
            <svg className="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11.934 11.2a1 1 0 010 1.6l-5.334 4A1 1 0 015 16V8a1 1 0 011.6-.8l5.334 4z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20 12a8 8 0 00-8-8v4" />
            </svg>
          </button>

          <div className="w-[1px] h-4 bg-white/5 mx-1" />

          {/* Downloads & Print */}
          <button
            onClick={handleDownload}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition"
            title="Download Document"
          >
            <svg className="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
          </button>
          <button
            onClick={handlePrint}
            className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 active:scale-95 transition"
            title="Print Document"
          >
            <svg className="h-4.5 w-4.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
            </svg>
          </button>
        </div>
      </div>

      {/* Main Workspace split */}
      <div className="flex-1 flex overflow-hidden min-h-0 relative">
        
        {/* COLLAPSIBLE PREMIUM SEARCH RESULTS PANEL */}
        {showSearchPanel && searchResults.length > 0 && (
          <div className="w-64 border-r border-white/5 bg-zinc-950/40 backdrop-blur-md flex flex-col shrink-0 overflow-hidden animate-fade-up z-10">
            <div className="h-10 border-b border-white/5 px-3 flex items-center justify-between bg-zinc-950/20 shrink-0">
              <span className="text-[10px] uppercase tracking-wider font-semibold text-zinc-400">Search Results</span>
              <button 
                onClick={() => setShowSearchPanel(false)}
                className="text-zinc-500 hover:text-white p-1 rounded transition"
              >
                ×
              </button>
            </div>
            
            {/* Snippet results scroll list */}
            <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
              {searchResults.map((match, idx) => (
                <button
                  key={idx}
                  onClick={() => jumpToMatch(idx)}
                  className={`w-full p-2.5 rounded-xl border text-left text-[11px] leading-relaxed transition ${
                    searchIndex === idx 
                      ? 'border-blue-500/25 bg-blue-500/5 text-blue-300' 
                      : 'border-white/5 bg-zinc-900/10 text-zinc-400 hover:bg-white/5 hover:text-zinc-200'
                  }`}
                >
                  <div className="flex items-center justify-between font-mono text-[9px] text-zinc-500 font-medium mb-1 shrink-0">
                    <span>MATCH {idx + 1}</span>
                    <span className="bg-white/5 px-1.5 py-0.5 rounded text-[8px]">PG {match.pageNum}</span>
                  </div>
                  <p className="line-clamp-2 select-none pointer-events-none">{match.snippet}</p>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Center scrollable canvas area */}
        <div
          ref={containerRef}
          style={{ touchAction: 'pan-x pan-y' }}
          className="flex-1 overflow-auto bg-[#101012] flex flex-col gap-8 p-6 scroll-smooth select-text"
        >
          {loading && !pdf ? (
            <div className="h-full w-full flex flex-col items-center justify-center gap-4 text-zinc-500">
              <div className="h-8 w-8 rounded-full border-2 border-zinc-800 border-t-blue-500 animate-spin" />
              <span className="text-xs font-mono tracking-widest uppercase">Assembling document...</span>
            </div>
          ) : (
            // Render virtualized pages
            Array.from({ length: numPages }, (_, index) => {
              const pageNum = index + 1;
              return (
                <PDFPage
                  key={pageNum}
                  pageNum={pageNum}
                  pdf={pdf}
                  zoom={zoom}
                  rotation={rotation}
                  onVisible={handlePageVisible}
                  appliedSearchQuery={appliedSearchQuery}
                  scrollToPage={scrollToPage}
                />
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
