import { useMemo } from 'react';
import type { MapWeatherPoint, LayerId } from '../../../types';

interface WeatherLayerProps {
  weatherPoints: MapWeatherPoint[];
  activeLayers: LayerId[];
}

export function WeatherLayer({ weatherPoints, activeLayers }: WeatherLayerProps) {
  if (!activeLayers.includes('weather') || weatherPoints.length === 0) return null;

  const paths = useMemo(() => 
    weatherPoints.slice(0, 100).map((wp, i) => ({
      key: i,
      d: getWeatherPath(wp),
    })), [weatherPoints]
  );

  return (
    <svg width="100%" height="100%" viewBox="0 0 600 500" preserveAspectRatio="xMidYMid meet" className="absolute inset-0 pointer-events-none opacity-60">
      <g stroke="#06B6D4" strokeWidth="1" fill="none">
        {paths.map((p) => (
          <path key={p.key} d={p.d} strokeDasharray="4,4" opacity="0.5" />
        ))}
      </g>
    </svg>
  );
}

function getWeatherPath(wp: MapWeatherPoint) {
  const x1 = wp.lon * -1 + 300;
  const y1 = wp.lat * -1 + 250;
  const dx = Math.cos(wp.wind_dir_deg * Math.PI / 180) * wp.wind_speed_100m;
  const dy = Math.sin(wp.wind_dir_deg * Math.PI / 180) * wp.wind_speed_100m;
  return 'M' + x1 + ',' + y1 + ' l' + dx + ',' + dy;
}