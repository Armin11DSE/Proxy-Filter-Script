import React, { useState, useEffect, useCallback } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { open } from '@tauri-apps/plugin-dialog';
import { writeText } from '@tauri-apps/plugin-clipboard-manager';
import { sendNotification, isPermissionGranted, requestPermission } from '@tauri-apps/plugin-notification';
import { Command } from '@tauri-apps/plugin-shell';
import { 
  Settings, 
  Play, 
  Square, 
  FolderOpen, 
  Copy, 
  FileText, 
  Monitor,
  AlertCircle,
  CheckCircle,
  Clock,
  Filter,
  Zap
} from 'lucide-react';
import './index.css';

interface AppConfig {
  countries: string;
  shadowsocks: boolean;
  vless: boolean;
  vmess: boolean;
  output_file: string;
  monitor_folder: string;
  monitor_pattern: string;
  auto_enabled: boolean;
  autostart: boolean;
  file_pattern: string;
}

interface FilterResult {
  success: boolean;
  kept_lines: number;
  total_lines: number;
  output_file: string;
}

interface FilterProgress {
  message: string;
  progress: number;
}

interface FileProcessedEvent {
  file_path: string;
  kept_lines: number;
  total_lines: number;
  success: boolean;
  message: string;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<'manual' | 'automation'>('manual');
  const [config, setConfig] = useState<AppConfig>({
    countries: 'USA',
    shadowsocks: false,
    vless: false,
    vmess: false,
    output_file: 'filtered_proxies.txt',
    monitor_folder: '',
    monitor_pattern: '*.txt',
    auto_enabled: false,
    autostart: false,
    file_pattern: './*.txt'
  });
  
  const [selectedFiles, setSelectedFiles] = useState<string[]>([]);
  const [isFiltering, setIsFiltering] = useState(false);
  const [progress, setProgress] = useState<FilterProgress>({ message: '', progress: 0 });
  const [logs, setLogs] = useState<string[]>([]);
  const [isMonitoring, setIsMonitoring] = useState(false);
  const [watcherId, setWatcherId] = useState<string | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [hasOutputFile, setHasOutputFile] = useState(false);

  // Load configuration on startup
  useEffect(() => {
    loadConfig();
    setupEventListeners();
    requestNotificationPermission();
  }, []);

  const requestNotificationPermission = async () => {
    let permissionGranted = await isPermissionGranted();
    if (!permissionGranted) {
      const permission = await requestPermission();
      permissionGranted = permission === 'granted';
    }
  };

  const loadConfig = async () => {
    try {
      const loadedConfig = await invoke<AppConfig>('load_config');
      setConfig(loadedConfig);
      if (loadedConfig.monitor_folder === '') {
        setConfig(prev => ({ ...prev, monitor_folder: '.' }));
      }
    } catch (error) {
      console.error('Failed to load config:', error);
      addLog('Failed to load configuration');
    }
  };

  const saveConfig = async () => {
    try {
      await invoke('save_config', { config });
      addLog('Configuration saved');
    } catch (error) {
      console.error('Failed to save config:', error);
      addLog('Failed to save configuration');
    }
  };

  const setupEventListeners = () => {
    listen<FilterProgress>('filter-progress', (event) => {
      setProgress(event.payload);
      addLog(event.payload.message);
    });

    listen<FileProcessedEvent>('file-processed', (event) => {
      const { payload } = event;
      addLog(payload.message);
      if (payload.success && payload.kept_lines > 0) {
        sendNotification({
          title: 'Proxy Filter',
          body: `Processed ${payload.file_path.split('/').pop()} - found ${payload.kept_lines} matching proxies`,
        });
      }
    });

    listen<string>('copy-to-clipboard', async (event) => {
      try {
        await writeText(event.payload);
        addLog('✓ Copied to clipboard');
      } catch (error) {
        addLog('✗ Failed to copy to clipboard');
      }
    });

    listen<string>('open-output-file', async (event) => {
      try {
        await invoke('open_file_external', { filePath: event.payload });
        addLog('✓ Opened output file');
      } catch (error) {
        addLog('✗ Failed to open output file');
      }
    });

    listen('toggle-monitoring-from-tray', () => {
      toggleMonitoring();
    });

    listen<string>('monitoring-started', (event) => {
      setWatcherId(event.payload);
      setIsMonitoring(true);
      addLog('✓ File monitoring started');
    });

    listen<string>('monitoring-stopped', () => {
      setWatcherId(null);
      setIsMonitoring(false);
      addLog('✗ File monitoring stopped');
    });
  };

  const addLog = useCallback((message: string) => {
    setLogs(prev => [...prev.slice(-49), `${new Date().toLocaleTimeString()}: ${message}`]);
  }, []);

  const handleFileSelect = async () => {
    try {
      const files = await open({
        multiple: true,
        filters: [
          { name: 'Text Files', extensions: ['txt'] },
          { name: 'All Files', extensions: ['*'] }
        ]
      });
      
      if (files && Array.isArray(files)) {
        setSelectedFiles(files);
        if (files.length === 1) {
          setConfig(prev => ({ ...prev, file_pattern: files[0] }));
        } else {
          setConfig(prev => ({ ...prev, file_pattern: `${files.length} files selected` }));
        }
      }
    } catch (error) {
      console.error('File selection error:', error);
    }
  };

  const handleOutputSelect = async () => {
    try {
      const file = await open({
        filters: [
          { name: 'Text Files', extensions: ['txt'] },
          { name: 'All Files', extensions: ['*'] }
        ]
      });
      
      if (file && typeof file === 'string') {
        setConfig(prev => ({ ...prev, output_file: file }));
      }
    } catch (error) {
      console.error('Output file selection error:', error);
    }
  };

  const handleFolderSelect = async () => {
    try {
      const folder = await open({
        directory: true
      });
      
      if (folder && typeof folder === 'string') {
        setConfig(prev => ({ ...prev, monitor_folder: folder }));
      }
    } catch (error) {
      console.error('Folder selection error:', error);
    }
  };

  const startFiltering = async () => {
    if (isFiltering) return;
    
    setIsFiltering(true);
    setProgress({ message: 'Starting...', progress: 0 });
    setLogs([]);
    setHasOutputFile(false);

    try {
      const files = selectedFiles.length > 0 ? selectedFiles : [config.file_pattern];
      const countries = config.countries.split(',').map(c => c.trim()).filter(c => c);
      const proxyTypes = [];
      
      if (config.shadowsocks) proxyTypes.push('shadowsocks');
      if (config.vless) proxyTypes.push('vless');
      if (config.vmess) proxyTypes.push('vmess');

      const result = await invoke<FilterResult>('filter_proxies', {
        files,
        countries,
        proxyTypes,
        outputFile: config.output_file
      });

      if (result.success) {
        setHasOutputFile(true);
        addLog(`✅ Filtering completed! Found ${result.kept_lines} matching proxies out of ${result.total_lines} total.`);
        
        await sendNotification({
          title: 'Proxy Filter',
          body: `Filtering completed! Found ${result.kept_lines} matching proxies.`
        });
      } else {
        addLog('❌ Filtering failed!');
      }
    } catch (error) {
      console.error('Filtering error:', error);
      addLog(`❌ Error during filtering: ${error}`);
    } finally {
      setIsFiltering(false);
      setProgress({ message: '', progress: 0 });
    }
  };

  const openOutputFile = async () => {
    try {
      await invoke('open_file_external', { filePath: config.output_file });
      addLog('✓ Opened output file');
    } catch (error) {
      addLog('✗ Failed to open output file');
    }
  };

  const copyToClipboard = async () => {
    try {
      const content = await window.fs?.readFile(config.output_file, { encoding: 'utf8' });
      if (content) {
        await writeText(content);
        addLog('✓ Copied to clipboard');
        await sendNotification({
          title: 'Proxy Filter',
          body: 'Content copied to clipboard!'
        });
      }
    } catch (error) {
      addLog('✗ Failed to copy to clipboard');
    }
  };

  const toggleMonitoring = async () => {
    try {
      if (isMonitoring && watcherId) {
        await invoke('stop_file_monitoring', { watcherId });
      } else {
        const countries = config.countries.split(',').map(c => c.trim()).filter(c => c);
        const proxyTypes = [];
        
        if (config.shadowsocks) proxyTypes.push('shadowsocks');
        if (config.vless) proxyTypes.push('vless');
        if (config.vmess) proxyTypes.push('vmess');

        await invoke('start_file_monitoring', {
          folderPath: config.monitor_folder,
          pattern: config.monitor_pattern,
          countries,
          proxyTypes,
          outputFile: config.output_file
        });
      }
    } catch (error) {
      console.error('Monitoring error:', error);
      addLog(`❌ Monitoring error: ${error}`);
    }
  };

  const ModernSection = ({ title, children, icon }: { title: string; children: React.ReactNode; icon: React.ReactNode }) => (
    <div className="modern-card animate-slide-up">
      <div className="modern-section-header flex items-center gap-3">
        {icon}
        {title}
      </div>
      <div className="p-6 space-y-4">
        {children}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-background text-text-primary">
      <div className="container mx-auto p-6 max-w-6xl">
        {/* Header */}
        <div className="flex items-center justify-between mb-8">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 bg-primary rounded-lg flex items-center justify-center">
              <Filter className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="text-3xl font-bold text-primary">Proxy Filter Pro</h1>
              <p className="text-text-secondary">Advanced proxy filtering with automation</p>
            </div>
          </div>
          <button
            onClick={() => setShowSettings(true)}
            className="modern-button modern-button-secondary flex items-center gap-2"
          >
            <Settings className="w-4 h-4" />
            Settings
          </button>
        </div>

        {/* Tabs */}
        <div className="flex space-x-1 mb-8 bg-surface rounded-lg p-1">
          <button
            className={`tab-button flex-1 flex items-center justify-center gap-2 ${
              activeTab === 'manual' ? 'tab-button-active bg-primary text-white' : ''
            }`}
            onClick={() => setActiveTab('manual')}
          >
            <Filter className="w-4 h-4" />
            Manual Filtering
          </button>
          <button
            className={`tab-button flex-1 flex items-center justify-center gap-2 ${
              activeTab === 'automation' ? 'tab-button-active bg-primary text-white' : ''
            }`}
            onClick={() => setActiveTab('automation')}
          >
            <Zap className="w-4 h-4" />
            Auto Monitoring
          </button>
        </div>

        {activeTab === 'manual' && (
          <div className="space-y-6">
            {/* File Selection */}
            <ModernSection title="File Selection" icon={<FolderOpen className="w-5 h-5" />}>
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-end">
                <div className="lg:col-span-2">
                  <label className="block text-sm font-medium text-text-secondary mb-2">
                    File Pattern
                  </label>
                  <input
                    type="text"
                    className="modern-input w-full"
                    value={config.file_pattern}
                    onChange={(e) => setConfig(prev => ({ ...prev, file_pattern: e.target.value }))}
                    placeholder="e.g., ./*.txt"
                  />
                </div>
                <div>
                  <button
                    onClick={handleFileSelect}
                    className="modern-button w-full flex items-center justify-center gap-2"
                  >
                    <FolderOpen className="w-4 h-4" />
                    Browse Files
                  </button>
                </div>
              </div>
            </ModernSection>

            {/* Filtering Options */}
            <ModernSection title="Filtering Options" icon={<Filter className="w-5 h-5" />}>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-2">
                    Countries
                  </label>
                  <input
                    type="text"
                    className="modern-input w-full"
                    value={config.countries}
                    onChange={(e) => setConfig(prev => ({ ...prev, countries: e.target.value }))}
                    placeholder="e.g., USA, UK, Germany"
                  />
                  <p className="text-xs text-text-secondary mt-1">
                    Comma-separated country names or codes
                  </p>
                </div>

                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-3">
                    Proxy Types
                  </label>
                  <div className="flex flex-wrap gap-4">
                    <label className="flex items-center space-x-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={config.shadowsocks}
                        onChange={(e) => setConfig(prev => ({ ...prev, shadowsocks: e.target.checked }))}
                        className="w-4 h-4 text-primary bg-surface border-gray-600 rounded focus:ring-primary focus:ring-2"
                      />
                      <span className="text-text-primary">Shadowsocks</span>
                    </label>
                    <label className="flex items-center space-x-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={config.vless}
                        onChange={(e) => setConfig(prev => ({ ...prev, vless: e.target.checked }))}
                        className="w-4 h-4 text-primary bg-surface border-gray-600 rounded focus:ring-primary focus:ring-2"
                      />
                      <span className="text-text-primary">VLESS</span>
                    </label>
                    <label className="flex items-center space-x-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={config.vmess}
                        onChange={(e) => setConfig(prev => ({ ...prev, vmess: e.target.checked }))}
                        className="w-4 h-4 text-primary bg-surface border-gray-600 rounded focus:ring-primary focus:ring-2"
                      />
                      <span className="text-text-primary">VMess</span>
                    </label>
                  </div>
                </div>
              </div>
            </ModernSection>

            {/* Output Options */}
            <ModernSection title="Output Options" icon={<FileText className="w-5 h-5" />}>
              <div className="space-y-4">
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-end">
                  <div className="lg:col-span-2">
                    <label className="block text-sm font-medium text-text-secondary mb-2">
                      Output File
                    </label>
                    <input
                      type="text"
                      className="modern-input w-full"
                      value={config.output_file}
                      onChange={(e) => setConfig(prev => ({ ...prev, output_file: e.target.value }))}
                      placeholder="filtered_proxies.txt"
                    />
                  </div>
                  <div>
                    <button
                      onClick={handleOutputSelect}
                      className="modern-button modern-button-secondary w-full flex items-center justify-center gap-2"
                    >
                      <FolderOpen className="w-4 h-4" />
                      Browse
                    </button>
                  </div>
                </div>

                <div className="flex flex-wrap gap-3">
                  <button
                    onClick={startFiltering}
                    disabled={isFiltering}
                    className={`modern-button modern-button-success flex items-center gap-2 ${
                      isFiltering ? 'opacity-50 cursor-not-allowed' : ''
                    }`}
                  >
                    <Play className="w-4 h-4" />
                    {isFiltering ? 'Filtering...' : 'Filter Proxies'}
                  </button>
                  
                  <button
                    onClick={openOutputFile}
                    disabled={!hasOutputFile}
                    className={`modern-button modern-button-secondary flex items-center gap-2 ${
                      !hasOutputFile ? 'opacity-50 cursor-not-allowed' : ''
                    }`}
                  >
                    <FileText className="w-4 h-4" />
                    Open Output
                  </button>
                  
                  <button
                    onClick={copyToClipboard}
                    disabled={!hasOutputFile}
                    className={`modern-button modern-button-secondary flex items-center gap-2 ${
                      !hasOutputFile ? 'opacity-50 cursor-not-allowed' : ''
                    }`}
                  >
                    <Copy className="w-4 h-4" />
                    Copy to Clipboard
                  </button>
                </div>

                {isFiltering && (
                  <div className="space-y-2">
                    <div className="progress-bar">
                      <div 
                        className="progress-bar-fill" 
                        style={{ width: `${progress.progress * 100}%` }}
                      />
                    </div>
                    <p className="text-sm text-text-secondary">{progress.message}</p>
                  </div>
                )}
              </div>
            </ModernSection>

            {/* Progress Logs */}
            <ModernSection title="Progress Log" icon={<Clock className="w-5 h-5" />}>
              <div className="bg-background rounded-lg p-4 h-64 overflow-y-auto font-mono text-sm">
                {logs.length === 0 ? (
                  <p className="text-text-secondary">No activity yet...</p>
                ) : (
                  logs.map((log, index) => (
                    <div key={index} className="py-1 border-b border-gray-800 last:border-0">
                      {log}
                    </div>
                  ))
                )}
              </div>
            </ModernSection>
          </div>
        )}

        {activeTab === 'automation' && (
          <div className="space-y-6">
            {/* Monitoring Status */}
            <ModernSection title="Monitoring Status" icon={<Monitor className="w-5 h-5" />}>
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-4">
                  <button
                    onClick={toggleMonitoring}
                    className={`modern-button flex items-center gap-2 ${
                      isMonitoring ? 'modern-button-warning' : 'modern-button-success'
                    }`}
                  >
                    {isMonitoring ? <Square className="w-4 h-4" /> : <Play className="w-4 h-4" />}
                    {isMonitoring ? 'Stop Monitoring' : 'Start Monitoring'}
                  </button>
                  
                  <div className="flex items-center space-x-2">
                    <div className={`status-indicator ${isMonitoring ? 'status-active' : 'status-inactive'}`} />
                    <span className="text-text-secondary">
                      {isMonitoring ? 'Monitoring active' : 'Not monitoring'}
                    </span>
                  </div>
                </div>
              </div>
            </ModernSection>

            {/* Configuration */}
            <ModernSection title="Configuration" icon={<Settings className="w-5 h-5" />}>
              <div className="space-y-4">
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-end">
                  <div className="lg:col-span-2">
                    <label className="block text-sm font-medium text-text-secondary mb-2">
                      Monitor Folder
                    </label>
                    <input
                      type="text"
                      className="modern-input w-full"
                      value={config.monitor_folder}
                      onChange={(e) => setConfig(prev => ({ ...prev, monitor_folder: e.target.value }))}
                      placeholder="Folder path to monitor"
                    />
                  </div>
                  <div>
                    <button
                      onClick={handleFolderSelect}
                      className="modern-button modern-button-secondary w-full flex items-center justify-center gap-2"
                    >
                      <FolderOpen className="w-4 h-4" />
                      Browse
                    </button>
                  </div>
                </div>

                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-2">
                    File Pattern
                  </label>
                  <input
                    type="text"
                    className="modern-input w-full"
                    value={config.monitor_pattern}
                    onChange={(e) => setConfig(prev => ({ ...prev, monitor_pattern: e.target.value }))}
                    placeholder="*.txt"
                  />
                </div>
              </div>
            </ModernSection>

            {/* Filter Settings Reference */}
            <ModernSection title="Filter Settings" icon={<AlertCircle className="w-5 h-5" />}>
              <div className="bg-warning/10 border border-warning/30 rounded-lg p-4">
                <p className="text-text-primary mb-2">
                  Auto monitoring will use the same filter settings configured in the Manual tab:
                </p>
                <ul className="text-text-secondary text-sm space-y-1 ml-4">
                  <li>• Countries: {config.countries || 'All countries'}</li>
                  <li>• Proxy types: {[
                    config.shadowsocks && 'Shadowsocks',
                    config.vless && 'VLESS', 
                    config.vmess && 'VMess'
                  ].filter(Boolean).join(', ') || 'All types'}</li>
                  <li>• Output file: {config.output_file}</li>
                </ul>
                <p className="text-xs text-text-secondary mt-3">
                  Configure these settings in the Manual tab first, then enable monitoring here.
                </p>
              </div>
            </ModernSection>

            {/* Auto Features */}
            <ModernSection title="Auto Features" icon={<CheckCircle className="w-5 h-5" />}>
              <div className="bg-success/10 border border-success/30 rounded-lg p-4">
                <p className="text-text-primary mb-3">
                  When a matching file is detected, the system will automatically:
                </p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-sm">
                  <div className="flex items-center gap-2 text-success">
                    <CheckCircle className="w-4 h-4" />
                    Filter proxies based on your criteria
                  </div>
                  <div className="flex items-center gap-2 text-success">
                    <CheckCircle className="w-4 h-4" />
                    Open the output file automatically
                  </div>
                  <div className="flex items-center gap-2 text-success">
                    <CheckCircle className="w-4 h-4" />
                    Copy filtered results to clipboard
                  </div>
                  <div className="flex items-center gap-2 text-success">
                    <CheckCircle className="w-4 h-4" />
                    Show system notifications
                  </div>
                  <div className="flex items-center gap-2 text-success">
                    <CheckCircle className="w-4 h-4" />
                    Run silently in background
                  </div>
                  <div className="flex items-center gap-2 text-success">
                    <CheckCircle className="w-4 h-4" />
                    Log all processing activities
                  </div>
                </div>
              </div>
            </ModernSection>
          </div>
        )}

        {/* Settings Modal */}
        {showSettings && (
          <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
            <div className="bg-surface rounded-lg p-6 w-full max-w-md mx-4">
              <h2 className="text-xl font-bold text-text-primary mb-4">Settings</h2>
              
              <div className="space-y-4">
                <div>
                  <label className="flex items-center space-x-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={config.autostart}
                      onChange={(e) => setConfig(prev => ({ ...prev, autostart: e.target.checked }))}
                      className="w-4 h-4 text-primary bg-surface border-gray-600 rounded focus:ring-primary focus:ring-2"
                    />
                    <span className="text-text-primary">Start with system (autostart)</span>
                  </label>
                  <p className="text-xs text-text-secondary mt-1 ml-6">
                    Application will start automatically when your system boots up.
                  </p>
                </div>

                <div className="bg-primary/10 border border-primary/30 rounded-lg p-4">
                  <h3 className="font-medium text-text-primary mb-2">System Tray</h3>
                  <p className="text-sm text-text-secondary">
                    The application runs in the system tray when minimized. Right-click the tray icon for quick actions:
                  </p>
                  <ul className="text-xs text-text-secondary mt-2 space-y-1 ml-4">
                    <li>• Show/Hide window</li>
                    <li>• Toggle monitoring</li>
                    <li>• Exit application</li>
                  </ul>
                </div>
              </div>

              <div className="flex justify-end space-x-3 mt-6">
                <button
                  onClick={() => setShowSettings(false)}
                  className="modern-button modern-button-secondary"
                >
                  Cancel
                </button>
                <button
                  onClick={() => {
                    saveConfig();
                    setShowSettings(false);
                  }}
                  className="modern-button"
                >
                  Save & Close
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}