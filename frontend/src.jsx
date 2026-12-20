
import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity, BarChart3, Bot, BookOpen, CheckCircle2, ChevronRight,
  CircleHelp, Cpu, Database, FileText, Gauge, LayoutDashboard,
  MessageSquare, RefreshCw, Send, ShieldCheck, Sparkles, Trash2,
  UploadCloud, Zap, AlertCircle, Wifi, Server, Clock3, Search,
  Menu, X, ArrowUpRight, LockKeyhole, BrainCircuit
} from 'lucide-react';
import {
  ResponsiveContainer, AreaChart, Area, CartesianGrid, XAxis,
  YAxis, Tooltip, BarChart, Bar
} from 'recharts';
import './style.css';

const API = 'http://127.0.0.1:8000';

const navigation = [
  { id: 'analytics', label: 'AI Analytics', icon: BarChart3 },
  { id: 'chat', label: 'AI Assistant', icon: MessageSquare },
  { id: 'monitor', label: 'System Monitor', icon: Activity },
  { id: 'knowledge', label: 'Knowledge Base', icon: Database },
  { id: 'documents', label: 'Documents', icon: FileText }
];

const suggestions = [
  'Explain the full wave rectifier.',
  'What is the purpose of a capacitor?',
  'Explain the working of a transistor.',
  'What is electromagnetic induction?'
];

function App() {
  const [tab, setTab] = useState('chat');
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);
  const [records, setRecords] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState('');
  const [uploadError, setUploadError] = useState(false);
  const [analytics, setAnalytics] = useState(null);
  const [logs, setLogs] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  async function refresh() {
    setRefreshing(true);
    try {
      const [s, r, d, a, l] = await Promise.all([
        fetch(API + '/api/v1/resource-status').then(x => {
          if (!x.ok) throw new Error('Resource status unavailable');
          return x.json();
        }),
        fetch(API + '/api/v1/records').then(x => {
          if (!x.ok) throw new Error('Knowledge records unavailable');
          return x.json();
        }),
        fetch(API + '/api/v1/documents').then(x => {
          if (!x.ok) throw new Error('Documents unavailable');
          return x.json();
        }),
        fetch(API + '/api/v1/analytics').then(x => {
          if (!x.ok) throw new Error('Analytics unavailable');
          return x.json();
        }),
        fetch(API + '/api/v1/logs').then(x => {
          if (!x.ok) throw new Error('Logs unavailable');
          return x.json();
        })
      ]);

      setStatus(s);
      setRecords(Array.isArray(r) ? r : (r.records || []));
      setDocuments(Array.isArray(d) ? d : (d.documents || []));
      setAnalytics(a);
      setLogs(Array.isArray(l) ? l : (l.logs || []));
    } catch (e) {
      setStatus(null);
      console.error('Dashboard refresh error:', e);
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 10000);
    return () => clearInterval(id);
  }, []);

  async function send(customQuestion) {
    const q = (customQuestion ?? question).trim();
    if (!q || busy) return;

    setQuestion('');
    setMessages(m => [...m, { role: 'user', text: q }]);
    setBusy(true);

    try {
      const res = await fetch(API + '/api/v1/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q })
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Request failed');

      setMessages(m => [...m, { role: 'assistant', ...data }]);
      refresh();
    } catch (e) {
      setMessages(m => [...m, {
        role: 'assistant',
        answer: 'I could not complete this request. Please check that the FastAPI backend is running and try again.',
        sources: [],
        routed_to: 'unavailable'
      }]);
    } finally {
      setBusy(false);
    }
  }

  async function uploadDocument() {
    if (!selectedFile || uploading) return;

    if (!selectedFile.name.toLowerCase().endsWith('.pdf')) {
      setUploadError(true);
      setUploadMessage('Please select a PDF file.');
      return;
    }

    const formData = new FormData();
    formData.append('file', selectedFile);
    setUploading(true);
    setUploadMessage('');

    try {
      const res = await fetch(API + '/api/v1/documents/upload', {
        method: 'POST',
        body: formData
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Upload failed');

      setUploadError(false);
      setUploadMessage('PDF uploaded and processed successfully.');
      setSelectedFile(null);
      const input = document.getElementById('pdf-upload');
      if (input) input.value = '';
      await refresh();
    } catch (e) {
      setUploadError(true);
      setUploadMessage(e.message || 'Could not upload the PDF.');
    } finally {
      setUploading(false);
    }
  }

  async function deleteDocument(id) {
    if (!window.confirm('Delete this document and its linked knowledge records?')) return;

    try {
      const res = await fetch(API + '/api/v1/documents/' + id, {
        method: 'DELETE'
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Delete failed');
      setUploadError(false);
      setUploadMessage('Document deleted successfully.');
      await refresh();
    } catch (e) {
      setUploadError(true);
      setUploadMessage(e.message || 'Could not delete document.');
    }
  }

  const filteredRecords = useMemo(() => {
    const term = searchTerm.toLowerCase();
    return records.filter(record => {
      const content = [
        record.content, record.text, record.question,
        record.answer, record.source, record.filename
      ].filter(Boolean).join(' ').toLowerCase();
      return content.includes(term);
    });
  }, [records, searchTerm]);

  const latencyData = useMemo(() => {
    return [...logs].slice(-12).map((log, index) => ({
      request: `#${log.id ?? index + 1}`,
      latency: Number(log.latency_ms) || 0
    }));
  }, [logs]);

  const routeCounts = useMemo(() => {
    const counts = {};
    logs.forEach(log => {
      const route = log.routed_to || 'unknown';
      counts[route] = (counts[route] || 0) + 1;
    });
    return Object.entries(counts).map(([route, count]) => ({
      route: route.replaceAll('_', ' '),
      count
    }));
  }, [logs]);

  const totalRequests = analytics?.total_requests ?? logs.length;
  const localRequests = analytics?.local_requests ?? 0;
  const cacheHits = analytics?.cache_hits ?? 0;
  const averageLatency = analytics?.average_latency_ms ?? 0;

  const cpu = status?.cpu_load_pct ?? status?.cpu_percent ?? status?.cpu_usage ?? 0;
  const ram = status?.ram_available_mb ?? status?.available_ram_mb ?? 0;
  const cloud = status?.cloud_api_enabled ?? false;

  function getRecordText(record) {
    return record.content || record.text || record.answer ||
      record.question || JSON.stringify(record);
  }

  function getDocumentName(doc) {
    return doc.filename || doc.original_filename || doc.name || `Document ${doc.id}`;
  }

  const pageInfo = {
    chat: ['AI ASSISTANT', 'Campus Intelligence', 'Ask questions from your local knowledge base.'],
    analytics: ['ANALYTICS OVERVIEW', 'Performance insights', 'Understand requests, routing and system activity.'],
    monitor: ['SYSTEM MONITOR', 'Infrastructure status', 'Live visibility into your local AI environment.'],
    knowledge: ['KNOWLEDGE CENTRE', 'Knowledge base', 'Explore the information available to your assistant.'],
    documents: ['DOCUMENT LIBRARY', 'Document management', 'Upload and manage your campus PDF resources.']
  }[tab];

  return (
    <div className="pro-shell">
      {sidebarOpen && (
        <button className="sidebar-backdrop" onClick={() => setSidebarOpen(false)} aria-label="Close menu" />
      )}

      <aside className={`pro-sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <div className="pro-brand">
          <div className="pro-brand-icon"><BrainCircuit size={25} /></div>
          <div>
            <div className="pro-brand-name">Smart Campus</div>
            <div className="pro-brand-sub">AI INTELLIGENCE PLATFORM</div>
          </div>
          <button className="mobile-close" onClick={() => setSidebarOpen(false)}><X size={19} /></button>
        </div>

        <div className="sidebar-section-label">WORKSPACE</div>
        <nav className="pro-nav">
          {navigation.map(item => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                className={`pro-nav-item ${tab === item.id ? 'active' : ''}`}
                onClick={() => {
                  setTab(item.id);
                  setSidebarOpen(false);
                }}
              >
                <Icon size={18} />
                <span>{item.label}</span>
                {tab === item.id && <ChevronRight size={16} className="nav-arrow" />}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="privacy-panel">
            <div className="privacy-icon"><ShieldCheck size={18} /></div>
            <div>
              <strong>Private by design</strong>
              <span>Local-first AI processing</span>
            </div>
          </div>
          <div className="sidebar-version">
            <span className="version-dot" />
            PS1 + PS7 Prototype
            <span>v1.0</span>
          </div>
        </div>
      </aside>

      <main className="pro-main">
        <header className="pro-topbar">
          <div className="topbar-left">
            <button className="mobile-menu" onClick={() => setSidebarOpen(true)}><Menu size={21} /></button>
            <div className="breadcrumb">Workspace <ChevronRight size={14} /> <strong>{pageInfo[0]}</strong></div>
          </div>
          <div className="topbar-actions">
            <div className={`connection-status ${status ? 'is-online' : 'is-offline'}`}>
              <span />
              {status ? 'Backend connected' : 'Backend unavailable'}
            </div>
            <button className="refresh-button" onClick={refresh} disabled={refreshing} title="Refresh dashboard">
              <RefreshCw size={17} className={refreshing ? 'spin' : ''} />
            </button>
          </div>
        </header>

        <div className="pro-content">
          <section className="page-heading">
            <div>
              <div className="page-eyebrow">{pageInfo[0]}</div>
              <h1>{pageInfo[1]}</h1>
              <p>{pageInfo[2]}</p>
            </div>
            <div className="heading-date">
              <div className="heading-date-icon"><Activity size={18} /></div>
              <div><strong>System overview</strong><span>Live workspace data</span></div>
            </div>
          </section>

          {tab === 'chat' && (
            <section className="pro-chat-layout">
              <div className="pro-chat-panel">
                <div className="panel-heading">
                  <div className="panel-heading-icon"><Bot size={19} /></div>
                  <div><strong>Campus AI Assistant</strong><span>Local knowledge intelligence</span></div>
                  <div className="assistant-ready"><span /> READY</div>
                </div>

                <div className="pro-conversation">
                  {messages.length === 0 ? (
                    <div className="pro-welcome">
                      <div className="welcome-orbit"><div><Sparkles size={30} /></div></div>
                      <div className="welcome-label">YOUR KNOWLEDGE, CONNECTED</div>
                      <h2>What would you like<br />to understand today?</h2>
                      <p>Ask a question and let your campus AI assistant find relevant information from the local knowledge base.</p>
                      <div className="suggestion-grid">
                        {suggestions.map((item, index) => (
                          <button key={index} onClick={() => send(item)}>
                            <span>{item}</span><ArrowUpRight size={16} />
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="pro-message-list">
                      {messages.map((m, index) => (
                        <div key={index} className={`pro-message ${m.role}`}>
                          <div className="message-avatar">
                            {m.role === 'user' ? 'U' : <Bot size={18} />}
                          </div>
                          <div className="message-content">
                            <div className="message-author">{m.role === 'user' ? 'You' : 'Campus AI'}</div>
                            <div className="message-bubble">
                              {m.role === 'user' ? m.text : (m.answer || 'No answer was returned.')}
                            </div>
                            {m.role === 'assistant' && (
                              <>
                                <div className="answer-meta">
                                  <span>{(m.routed_to || 'local').replaceAll('_', ' ')}</span>
                                  {m.confidence != null && <span>Confidence: {Math.round(Number(m.confidence) * 100)}%</span>}
                                  {m.latency_ms != null && <span>{m.latency_ms} ms</span>}
                                </div>
                                {Array.isArray(m.sources) && m.sources.length > 0 && (
                                  <div className="answer-sources">
                                    <strong>REFERENCES</strong>
                                    {m.sources.map((source, i) => (
                                      <span key={i}>Reference {i + 1}: {typeof source === 'string' ? source : (source.title || source.source || source.content || JSON.stringify(source))}</span>
                                    ))}
                                  </div>
                                )}
                              </>
                            )}
                          </div>
                        </div>
                      ))}
                      {busy && (
                        <div className="pro-message assistant">
                          <div className="message-avatar"><Bot size={18} /></div>
                          <div className="message-content">
                            <div className="message-author">Campus AI</div>
                            <div className="thinking-bubble"><span /><span /><span /> Searching local knowledge...</div>
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                <form className="pro-composer" onSubmit={e => { e.preventDefault(); send(); }}>
                  <input
                    value={question}
                    onChange={e => setQuestion(e.target.value)}
                    placeholder="Ask anything about your campus knowledge..."
                    disabled={busy}
                  />
                  <button type="submit" disabled={busy || !question.trim()} aria-label="Send question">
                    <Send size={18} />
                  </button>
                </form>
                <div className="composer-footnote"><LockKeyhole size={12} /> Your questions are processed through the local AI environment.</div>
              </div>

              <div className="chat-side-column">
                <div className="insight-card routing-card">
                  <div className="insight-heading"><span className="insight-icon"><Zap size={17} /></span> PROCESSING ENGINE</div>
                  <h3>Local AI routing</h3>
                  <p>Questions are processed using your local inference environment.</p>
                  <div className="engine-status"><span /> Local model available</div>
                  <div className="engine-model">QWEN 2.5 · 1.5B</div>
                </div>

                <div className="insight-card">
                  <div className="insight-heading"><span className="insight-icon green"><Database size={17} /></span> KNOWLEDGE BASE</div>
                  <div className="side-metric">{records.length}</div>
                  <p>Knowledge records available for retrieval.</p>
                  <button className="insight-link" onClick={() => setTab('knowledge')}>Explore records <ArrowUpRight size={15} /></button>
                </div>

                <div className="insight-card privacy-insight">
                  <div className="privacy-large"><ShieldCheck size={22} /></div>
                  <h3>Offline-first architecture</h3>
                  <p>Cloud API integration is currently disabled. Your prototype uses local processing.</p>
                  <span className="offline-tag"><span /> CLOUD DISABLED</span>
                </div>
              </div>
            </section>
          )}

          {tab === 'analytics' && (
            <section className="pro-section">
              <div className="pro-kpi-grid">
                <Kpi icon={<Activity />} label="Total requests" value={totalRequests} note="Recorded requests" />
                <Kpi icon={<Bot />} label="Local model requests" value={localRequests} note="Processed locally" />
                <Kpi icon={<Database />} label="Cache hits" value={cacheHits} note="Responses served from cache" />
                <Kpi icon={<Clock3 />} label="Average latency" value={`${Number(averageLatency).toFixed(0)} ms`} note="Average response time" />
              </div>

              <div className="pro-chart-grid">
                <div className="pro-panel chart-panel">
                  <div className="pro-panel-title"><div><h3>Request response time</h3><p>Latency across the latest recorded requests</p></div><span className="chart-label">RECENT ACTIVITY</span></div>
                  {latencyData.length ? (
                    <div className="chart-area">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={latencyData}>
                          <defs><linearGradient id="latencyFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#159b72" stopOpacity={0.25} /><stop offset="95%" stopColor="#159b72" stopOpacity={0.01} /></linearGradient></defs>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e9edf0" />
                          <XAxis dataKey="request" tick={{ fontSize: 11, fill: '#8995a3' }} axisLine={false} tickLine={false} />
                          <YAxis tick={{ fontSize: 11, fill: '#8995a3' }} axisLine={false} tickLine={false} />
                          <Tooltip />
                          <Area type="monotone" dataKey="latency" name="Latency (ms)" stroke="#159b72" strokeWidth={2.5} fill="url(#latencyFill)" />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <EmptyState text="No request history is available yet." />}
                </div>

                <div className="pro-panel chart-panel">
                  <div className="pro-panel-title"><div><h3>Recent route distribution</h3><p>Routing methods in available logs</p></div><span className="chart-label">ROUTE MIX</span></div>
                  {routeCounts.length ? (
                    <div className="chart-area">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={routeCounts} layout="vertical" margin={{ left: 8, right: 18 }}>
                          <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e9edf0" />
                          <XAxis type="number" tick={{ fontSize: 11, fill: '#8995a3' }} axisLine={false} tickLine={false} />
                          <YAxis type="category" dataKey="route" width={110} tick={{ fontSize: 11, fill: '#667586' }} axisLine={false} tickLine={false} />
                          <Tooltip />
                          <Bar dataKey="count" name="Requests" fill="#159b72" radius={[0, 5, 5, 0]} barSize={22} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  ) : <EmptyState text="Route data will appear after requests are recorded." />}
                </div>
              </div>

              <div className="pro-panel">
                <div className="pro-panel-title"><div><h3>Recent request activity</h3><p>Latest records from the request log</p></div><span className="chart-label">{logs.length} LOG ENTRIES</span></div>
                <div className="pro-table-wrap">
                  <table className="pro-table">
                    <thead><tr><th>REQUEST</th><th>ROUTE</th><th>CONFIDENCE</th><th>LATENCY</th><th>TIME</th></tr></thead>
                    <tbody>
                      {logs.slice(-10).reverse().map((log, index) => (
                        <tr key={log.id ?? index}>
                          <td className="request-cell">{log.question || `Request ${log.id ?? index + 1}`}</td>
                          <td><span className="table-route">{(log.routed_to || 'unknown').replaceAll('_', ' ')}</span></td>
                          <td>{log.confidence == null ? '—' : `${Math.round(Number(log.confidence) * 100)}%`}</td>
                          <td>{log.latency_ms == null ? '—' : `${log.latency_ms} ms`}</td>
                          <td>{log.created_at || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!logs.length && <EmptyState text="No requests have been logged yet." />}
                </div>
              </div>
            </section>
          )}

          {tab === 'monitor' && (
            <section className="pro-section">
              <div className="pro-kpi-grid">
                <Kpi icon={<Cpu />} label="CPU utilisation" value={`${Number(cpu).toFixed(1)}%`} note="Current system usage" />
                <Kpi icon={<Gauge />} label="Available RAM" value={ram ? `${(Number(ram) / 1024).toFixed(2)} GB` : '—'} note="Available system memory" />
                <Kpi icon={<Database />} label="Knowledge records" value={records.length} note="Local SQLite records" />
                <Kpi icon={<Wifi />} label="Cloud API" value={cloud ? 'Enabled' : 'Disabled'} note="Current configuration" />
              </div>

              <div className="monitor-grid">
                <div className="pro-panel monitor-main-panel">
                  <div className="pro-panel-title"><div><h3>System health</h3><p>Current backend and local AI environment</p></div><span className={`health-pill ${status ? 'healthy' : 'unhealthy'}`}><span />{status ? 'CONNECTED' : 'UNAVAILABLE'}</span></div>
                  <div className="health-overview">
                    <div className="health-symbol"><Server size={30} /></div>
                    <div><strong>{status ? 'Backend operational' : 'Backend connection unavailable'}</strong><span>{status ? 'The dashboard is receiving data from the FastAPI service.' : 'Start the FastAPI backend and refresh this dashboard.'}</span></div>
                  </div>
                  <div className="monitor-details">
                    <div><span>API service</span><strong>{status ? 'Connected' : 'Not connected'}</strong></div>
                    <div><span>AI processing</span><strong>Local inference</strong></div>
                    <div><span>Knowledge storage</span><strong>SQLite database</strong></div>
                    <div><span>Cloud integration</span><strong>Disabled</strong></div>
                  </div>
                </div>
                <div className="pro-panel monitor-side-panel">
                  <div className="pro-panel-title"><div><h3>Environment</h3><p>Active configuration</p></div></div>
                  <div className="environment-row"><div className="environment-icon"><BrainCircuit size={17} /></div><div><strong>Answer model</strong><span>qwen2.5:1.5b</span></div><CheckCircle2 size={17} className="environment-check" /></div>
                  <div className="environment-row"><div className="environment-icon"><Database size={17} /></div><div><strong>Embedding model</strong><span>nomic-embed-text</span></div><CheckCircle2 size={17} className="environment-check" /></div>
                  <div className="environment-row"><div className="environment-icon"><ShieldCheck size={17} /></div><div><strong>Architecture</strong><span>Offline-first prototype</span></div><CheckCircle2 size={17} className="environment-check" /></div>
                </div>
              </div>
            </section>
          )}

          {tab === 'knowledge' && (
            <section className="pro-section">
              <div className="knowledge-summary">
                <div><div className="page-eyebrow">LOCAL INFORMATION STORE</div><h2>Knowledge records</h2><p>Search the records available to your AI assistant.</p></div>
                <div className="knowledge-count"><Database size={20} /><strong>{records.length}</strong><span>TOTAL RECORDS</span></div>
              </div>
              <div className="pro-panel knowledge-panel">
                <div className="knowledge-toolbar">
                  <div><h3>Knowledge collection</h3><p>Search through stored knowledge content</p></div>
                  <div className="knowledge-search"><Search size={17} /><input value={searchTerm} onChange={e => setSearchTerm(e.target.value)} placeholder="Search records..." /></div>
                </div>
                <div className="knowledge-list">
                  {filteredRecords.map((record, index) => (
                    <div className="knowledge-item" key={record.id ?? index}>
                      <div className="knowledge-item-icon"><BookOpen size={18} /></div>
                      <div className="knowledge-item-body">
                        <div className="knowledge-item-title">Knowledge record #{record.id ?? index + 1}</div>
                        <p>{getRecordText(record).slice(0, 500)}{getRecordText(record).length > 500 ? '…' : ''}</p>
                        <div className="knowledge-item-meta">
                          {record.source && <span>{record.source}</span>}
                          {record.document_id && <span>Document ID: {record.document_id}</span>}
                        </div>
                      </div>
                    </div>
                  ))}
                  {!filteredRecords.length && <EmptyState text={records.length ? 'No matching records found.' : 'Your knowledge base is currently empty.'} />}
                </div>
              </div>
            </section>
          )}

          {tab === 'documents' && (
            <section className="pro-section">
              <div className="document-intro">
                <div className="document-intro-icon"><FileText size={23} /></div>
                <div><h2>Manage your resources</h2><p>Upload PDF materials to expand your local campus knowledge base.</p></div>
              </div>

              <div className="document-grid">
                <div className="pro-panel upload-panel">
                  <div className="pro-panel-title"><div><h3>Upload a document</h3><p>Add a PDF to your knowledge collection</p></div></div>
                  <label className="pro-upload-zone" htmlFor="pdf-upload">
                    <div className="upload-cloud-icon"><UploadCloud size={27} /></div>
                    <strong>Choose a PDF document</strong>
                    <span>Select a file from your computer</span>
                    <div className="upload-browse">Browse files</div>
                    <small>PDF files · Maximum size 10 MB</small>
                  </label>
                  <input id="pdf-upload" type="file" accept=".pdf,application/pdf" hidden onChange={e => setSelectedFile(e.target.files?.[0] || null)} />
                  {selectedFile && <div className="selected-file"><FileText size={17} /><span>{selectedFile.name}</span><button onClick={() => { setSelectedFile(null); document.getElementById('pdf-upload').value = ''; }}><X size={16} /></button></div>}
                  <button className="pro-primary-button" onClick={uploadDocument} disabled={!selectedFile || uploading}>
                    {uploading ? <><RefreshCw size={16} className="spin" /> Processing PDF...</> : <><UploadCloud size={17} /> Upload document</>}
                  </button>
                  {uploadMessage && <div className={`upload-feedback ${uploadError ? 'error' : 'success'}`}>{uploadError ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}{uploadMessage}</div>}
                  <div className="upload-note"><ShieldCheck size={15} /> Documents are stored and processed by your local backend.</div>
                </div>

                <div className="pro-panel document-list-panel">
                  <div className="pro-panel-title"><div><h3>Uploaded documents</h3><p>Your managed PDF library</p></div><span className="document-total">{documents.length} FILES</span></div>
                  <div className="uploaded-documents">
                    {documents.map((doc, index) => (
                      <div className="uploaded-document" key={doc.id ?? index}>
                        <div className="pdf-file-icon"><FileText size={19} /></div>
                        <div className="uploaded-document-info"><strong>{getDocumentName(doc)}</strong><span>{doc.created_at || doc.uploaded_at || 'PDF document'}</span></div>
                        <button className="document-delete-button" onClick={() => deleteDocument(doc.id)} title="Delete document"><Trash2 size={17} /></button>
                      </div>
                    ))}
                    {!documents.length && <EmptyState text="No documents uploaded yet." />}
                  </div>
                </div>
              </div>
            </section>
          )}

          <footer className="pro-footer">
            <span>SMART CAMPUS AI</span>
            <span>PS1 + PS7 · AI ROUTING & LOCAL KNOWLEDGE SYSTEM</span>
          </footer>
        </div>
      </main>
    </div>
  );
}

function Kpi({ icon, label, value, note }) {
  return (
    <div className="pro-kpi-card">
      <div className="kpi-top"><div className="kpi-icon">{icon}</div><span className="kpi-indicator"><span /> LIVE</span></div>
      <div className="kpi-label">{label}</div>
      <div className="kpi-value">{value}</div>
      <div className="kpi-note">{note}</div>
    </div>
  );
}

function EmptyState({ text }) {
  return <div className="pro-empty"><div><CircleHelp size={21} /></div><span>{text}</span></div>;
}

createRoot(document.getElementById('root')).render(<App />);
