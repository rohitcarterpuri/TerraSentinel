import { useState, useEffect, useRef, useCallback } from 'react';
import { getStoredToken } from '../services/api';

export function useWebSocket(url: string, onMessage: (data: any) => void) {
  const [isConnected, setIsConnected] = useState(false);
  const [error, setError] = useState<Event | null>(null);
  
  const wsRef = useRef<WebSocket | null>(null);
  const retryCount = useRef(0);
  const maxRetries = 10;
  
  const connect = useCallback(() => {
    try {
      const token = getStoredToken();
      if (!token) return;
      
      const wsUrl = new URL(url);
      wsUrl.searchParams.append('token', token);
      
      const ws = new WebSocket(wsUrl.toString());
      
      ws.onopen = () => {
        setIsConnected(true);
        setError(null);
        retryCount.current = 0; // reset on success
      };
      
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          onMessage(data);
        } catch (e) {
          console.error("WebSocket payload error:", e);
        }
      };
      
      ws.onclose = () => {
        setIsConnected(false);
        // Exponential backoff
        if (retryCount.current < maxRetries) {
          const timeout = Math.min(1000 * Math.pow(2, retryCount.current), 10000);
          retryCount.current += 1;
          setTimeout(connect, timeout);
        }
      };
      
      ws.onerror = (e) => {
        setError(e);
        ws.close();
      };
      
      wsRef.current = ws;
    } catch (e) {
      console.error("WebSocket setup failed:", e);
    }
  }, [url, onMessage]);

  useEffect(() => {
    connect();
    return () => {
      if (wsRef.current) {
        // Prevent reconnect loop on intentional unmount
        wsRef.current.onclose = null; 
        wsRef.current.close();
      }
    };
  }, [connect]);

  return { isConnected, error };
}
