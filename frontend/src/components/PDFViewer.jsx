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
        root: null, // relative to viewport
        rootMargin: '600px', // start pre-rendering pages 600px before they enter viewport
        threshold: 0.1,
      }
    );

    if (containerRef.current) {
      observer.observe(containerRef.current);
    }

    return () => observer.disconnect();
  }, [pageNum, onVisible]);

  // Load page dimensions once to render precise placeholder skeleton size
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

  // Swap width and height if page is rotated landscape (90 or 270 degrees)
  const isLandscape = rotation === 90 || rotation === 270;
  const scaleWidth = (isLandscape ? pageHeight : pageWidth) * zoom;
  const scaleHeight = (isLandscape ? pageWidth : pageHeight) * zoom;

  // Render canvas, textLayer, and annotationLayer
  useEffect(() => {
    if (!isVisible || !pdf) return;

    let active = true;

    async function renderPage() {
      try {
        // Cancel any active drawing tasks to prevent canvas tearing or collisions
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

        // Set canvas sizing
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

        // 2. Draw active search matches directly on the canvas context (precise highlights)
        if (appliedSearchQuery && appliedSearchQuery.trim()) {
          const textContent = await page.getTextContent();
          const query = appliedSearchQuery.toLowerCase();
          context.save();
          context.scale(dpr, dpr); // scale highlights to match high-res canvas context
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
                
                // Get converted viewport rectangle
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

        // 3. Render HTML Text Layer for selectable, searchable text selection
        textLayerDiv.innerHTML = '';
        const textContent = await page.getTextContent();
        if (!active) return;

        if (window.pdfjsLib.TextLayer) {
          // Class based TextLayer (v3.x+)
          const textLayer = new window.pdfjsLib.TextLayer({
            container: textLayerDiv,
            textContentSource: textContent,
            viewport: cssViewport,
          });
          textLayerTaskRef.current = textLayer;
          await textLayer.render();
        } else if (window.pdfjsLib.renderTextLayer) {
          // Fallback to function based renderTextLayer (v2.x)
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

        // 4. Render HTML Annotation Layer for clickable hyperlinks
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
      className="relative shadow-2xl border border-white/5 bg-zinc-950 rounded-lg shrink-0 mb-6 mx-auto select-text"
    >
      {isVisible ? (
        <>
          {/* Native high-fidelity canvas */}
          <canvas ref={canvasRef} className="absolute inset-0 z-0 select-none pointer-events-none" />
          
          {/* Text layer for copy-pasting selection */}
          <div
            ref={textLayerRef}
            className="textLayer absolute inset-0 z-10 select-text overflow-hidden"
            style={{
              width: `${scaleWidth}px`,
              height: `${scaleHeight}px`,
            }}
          />

          {/* Annotation overlay layer */}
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
        // Visual skeleton loader placeholder matching exact dimensions
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-zinc-900/10 text-zinc-600 text-xs gap-3">
          <div className="h-5 w-5 rounded-full border-2 border-zinc-800 border-t-zinc-500 animate-spin" />
          <span>Page {pageNum}</span>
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
  const [searchQuery, setSearchQuery] = useState('');
  const [appliedSearchQuery, setAppliedSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [searchIndex, setSearchIndex] = useState(-1);
  const [searchStatus, setSearchStatus] = useState('');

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

  // Touch zoom, two-finger pan, and wheel zoom with high performance passive/non-passive listener toggles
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

    // Attach key listener to detect Ctrl triggers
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
        addWheelListener();
        
        // 1. Zoom references
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        touchStartDistRef.current = dist;
        touchStartZoomRef.current = zoomRef.current;

        // 2. Pan references (midpoint of the two fingers)
        const midX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
        const midY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
        touchStartMidRef.current = { x: midX, y: midY };

        // 3. Scroll position of container at touch start
        touchStartScrollRef.current = {
          left: container.scrollLeft,
          top: container.scrollTop
        };
      }
    };

    const handleTouchMove = (e) => {
      if (e.touches.length === 2 && touchStartDistRef.current > 0) {
        e.preventDefault(); // prevent default pinch browser zoom

        // A. Handle panning with two fingers
        const midX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
        const midY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
        const dx = midX - touchStartMidRef.current.x;
        const dy = midY - touchStartMidRef.current.y;

        container.scrollLeft = touchStartScrollRef.current.left - dx;
        container.scrollTop = touchStartScrollRef.current.top - dy;

        // B. Handle zooming with two fingers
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

    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    container.addEventListener('touchstart', handleTouchStart, { passive: false });
    container.addEventListener('touchmove', handleTouchMove, { passive: false });
    container.addEventListener('touchend', handleTouchEnd);

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
      container.removeEventListener('touchstart', handleTouchStart);
      container.removeEventListener('touchmove', handleTouchMove);
      container.removeEventListener('touchend', handleTouchEnd);
      removeWheelListener();
    };
  }, []);

  // Fetch document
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
        
        // Let component mount, then scroll to the initial page
        setTimeout(() => {
          if (active) {
            scrollToPage(initialPage || 1, true);
          }
        }, 100);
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

  // Clean up PDF on unmount
  useEffect(() => {
    return () => {
      if (pdf) {
        pdf.destroy().catch((err) => console.warn('Error destroying PDF instance:', err));
      }
    };
  }, [pdf]);

  // Reset search when input is cleared
  useEffect(() => {
    if (!searchQuery.trim()) {
      setAppliedSearchQuery('');
      setSearchResults([]);
      setSearchStatus('');
      setSearchIndex(-1);
    }
  }, [searchQuery]);

  // Handle citation clicks
  useEffect(() => {
    if (initialPage && initialPage <= numPages && initialPage > 0) {
      scrollToPage(Number(initialPage));
    }
  }, [initialPage, numPages]);

  // Scroll to a specific page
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

  // Scroll anchoring: preserve active page centered when zoom scale changes
  useEffect(() => {
    if (pdf && zoom !== lastZoomRef.current) {
      lastZoomRef.current = zoom;
      scrollToPage(currentPage, true);
    }
  }, [zoom, pdf, currentPage, scrollToPage]);

  // Page input changes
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

  // Search indexing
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
        scrollToPage(matches[0]);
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
    scrollToPage(searchResults[nextIdx]);
  };

  const prevSearchMatch = () => {
    if (searchResults.length === 0) return;
    const prevIdx = (searchIndex - 1 + searchResults.length) % searchResults.length;
    setSearchIndex(prevIdx);
    scrollToPage(searchResults[prevIdx]);
  };

  // Fit width and fit page functions
  const handleFitToWidth = async () => {
    if (!pdf || !containerRef.current) return;
    try {
      const firstPage = await pdf.getPage(1);
      const viewport = firstPage.getViewport({ scale: 1, rotation });
      const containerWidth = containerRef.current.clientWidth - 48; // padding offset
      const fitZoom = Math.min(3.0, Math.max(0.5, containerWidth / viewport.width));
      setZoom(fitZoom);
    } catch (err) {
      console.error('Fit to width error:', err);
    }
  };

  const handleFitToPage = () => {
    setZoom(1.15); // Reset to default zoom factor
  };

  // Download PDF file
  const handleDownload = () => {
    if (!pdfUrl) return;
    const a = document.createElement('a');
    a.href = pdfUrl;
    a.download = pdfUrl.split('/').pop() || 'document.pdf';
    a.click();
  };

  // Print PDF file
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
    <div className="h-full w-full flex flex-col bg-[#0B0B0D] overflow-hidden text-zinc-300">
      
      {/* Search and Navigation Toolbar */}
      <div className="shrink-0 h-11 border-b border-white/5 bg-zinc-950/45 px-3 flex items-center justify-between gap-4 select-none flex-wrap sm:flex-nowrap">
        
        {/* Left Side: Page navigation and indicator */}
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => {
              const prevPage = Math.max(1, currentPage - 1);
              scrollToPage(prevPage);
            }}
            disabled={currentPage === 1}
            className="p-1.5 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition disabled:opacity-20"
            title="Previous Page"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          
          <div className="flex items-center gap-1">
            <input
              type="text"
              value={inputPage}
              onChange={handlePageInputChange}
              onKeyDown={handlePageInputKeyDown}
              onBlur={handlePageInputBlur}
              className="w-10 bg-zinc-900/60 border border-white/5 rounded text-center text-xs font-mono py-0.5 text-white focus:outline-none focus:border-blue-500/50"
              title="Type page number and press Enter"
            />
            <span className="text-[11px] text-zinc-500 font-mono">/ {numPages || '-'}</span>
          </div>

          <button
            onClick={() => {
              const nextPage = Math.min(numPages, currentPage + 1);
              scrollToPage(nextPage);
            }}
            disabled={currentPage === numPages || numPages === 0}
            className="p-1.5 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition disabled:opacity-20"
            title="Next Page"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.2} d="M9 5l7 7-7 7" />
            </svg>
          </button>
        </div>

        {/* Center: Search & Zoom */}
        <div className="flex items-center gap-4">
          {/* Search form */}
          <form onSubmit={handleSearch} className="flex items-center bg-zinc-900/40 border border-white/5 rounded-lg px-2 h-7 min-w-[160px] max-w-[220px]">
            <input
              type="text"
              placeholder="Find inside PDF..."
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
                  className="text-zinc-500 hover:text-white text-[10px]"
                  title="Previous Match"
                >
                  ▲
                </button>
                <button
                  type="button"
                  onClick={nextSearchMatch}
                  className="text-zinc-500 hover:text-white text-[10px]"
                  title="Next Match"
                >
                  ▼
                </button>
              </div>
            )}
          </form>

          {/* Zoom controls */}
          <div className="flex items-center gap-1 border-l border-white/5 pl-4">
            <button
              onClick={() => setZoom((z) => Math.max(0.5, z - 0.15))}
              className="p-1 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition"
              title="Zoom Out"
            >
              <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M20 12H4" />
              </svg>
            </button>
            <span className="text-[10px] text-zinc-400 font-mono w-10 text-center select-none">
              {Math.round(zoom * 100)}%
            </span>
            <button
              onClick={() => setZoom((z) => Math.min(3.0, z + 0.15))}
              className="p-1 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition"
              title="Zoom In"
            >
              <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 4v16m8-8H4" />
              </svg>
            </button>
            
            {/* Auto fit actions */}
            <button
              onClick={handleFitToWidth}
              className="p-1 ml-1 text-zinc-500 hover:text-white hover:bg-white/5 rounded text-[10px] uppercase font-semibold transition"
              title="Fit to Width"
            >
              Width
            </button>
            <button
              onClick={handleFitToPage}
              className="p-1 text-zinc-500 hover:text-white hover:bg-white/5 rounded text-[10px] uppercase font-semibold transition"
              title="Fit to Page"
            >
              Fit
            </button>
          </div>
        </div>

        {/* Right Side: Rotations, Download, Print */}
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setRotation((r) => (r - 90 + 360) % 360)}
            className="p-1.5 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition"
            title="Rotate Counter-Clockwise"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12.066 11.2a1 1 0 000 1.6l5.334 4A1 1 0 0019 16V8a1 1 0 00-1.6-.8l-5.334 4z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 12a8 8 0 018-8v4" />
            </svg>
          </button>
          <button
            onClick={() => setRotation((r) => (r + 90) % 360)}
            className="p-1.5 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition"
            title="Rotate Clockwise"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11.934 11.2a1 1 0 010 1.6l-5.334 4a1 1 0 011.6-.8l5.334 4z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20 12a8 8 0 00-8-8v4" />
            </svg>
          </button>

          <div className="w-[1px] h-4 bg-white/5 mx-1" />

          <button
            onClick={handleDownload}
            className="p-1.5 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition"
            title="Download PDF"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
          </button>
          <button
            onClick={handlePrint}
            className="p-1.5 rounded text-zinc-500 hover:text-white hover:bg-white/5 transition"
            title="Print PDF"
          >
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
            </svg>
          </button>
        </div>
      </div>

      {/* Main Workspace split */}
      <div className="flex-1 flex overflow-hidden min-h-0 relative">
        
        {/* Center scrollable canvas area */}
        <div
          ref={containerRef}
          style={{ touchAction: 'pan-x pan-y' }}
          className="flex-1 overflow-auto bg-[#121215] flex flex-col gap-6 p-6 scroll-smooth select-text"
        >
          {loading && !pdf ? (
            <div className="h-full w-full flex items-center justify-center">
              <div className="h-7 w-7 rounded-full border-2 border-zinc-800 border-t-blue-500 animate-spin" />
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
