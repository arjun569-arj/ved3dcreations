import React, { Suspense, useEffect, useRef, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import { cn } from '../lib/utils';

const hasWebGL = () => {
  try {
    const canvas = document.createElement('canvas');
    return !!(window.WebGLRenderingContext && (canvas.getContext('webgl2') || canvas.getContext('webgl')));
  } catch {
    return false;
  }
};

class SceneErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error) {
    console.warn('3D scene disabled:', error);
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

/**
 * Mounts a lazily-loaded react-three-fiber scene only when it nears the viewport,
 * pauses rendering while off-screen, and falls back gracefully without WebGL.
 * `component` must be a React.lazy component accepting { active, reducedMotion }.
 */
export default function Scene3D({ component: Component, className, fallback = null, ...props }) {
  const ref = useRef(null);
  const reducedMotion = useReducedMotion();
  const [supported] = useState(() => typeof window !== 'undefined' && hasWebGL());
  const [mounted, setMounted] = useState(false);
  const [active, setActive] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || !supported) return undefined;
    const observer = new IntersectionObserver(
      ([entry]) => {
        setActive(entry.isIntersecting);
        if (entry.isIntersecting) setMounted(true);
      },
      { rootMargin: '200px' }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [supported]);

  return (
    <div ref={ref} className={cn('relative', className)} aria-hidden>
      {supported && mounted ? (
        <SceneErrorBoundary fallback={fallback}>
          <Suspense fallback={fallback}>
            <Component active={active} reducedMotion={!!reducedMotion} {...props} />
          </Suspense>
        </SceneErrorBoundary>
      ) : (
        fallback
      )}
    </div>
  );
}
