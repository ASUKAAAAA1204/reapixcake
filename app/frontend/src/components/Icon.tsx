import React from "react";

const S = (p: React.ReactNode, size = 18) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
       stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
    {p}
  </svg>
);

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  switch (name) {
    case "search": return S(<><circle cx="10.5" cy="10.5" r="6.5" /><path d="M15.5 15.5L20 20" /></>, size);
    case "sparkle": return S(<><path d="M12 3l1.6 4.6L18 9.2l-4.4 1.6L12 15.4l-1.6-4.6L6 9.2l4.4-1.6z" /><path d="M18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z" /></>, size);
    case "image": return S(<><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="8.5" cy="9" r="1.5" /><path d="M3 16l5-4 4 3 4-4 5 5" /></>, size);
    case "sliders": return S(<><path d="M4 7h16M4 12h16M4 17h16" /><circle cx="9" cy="7" r="2" /><circle cx="15" cy="12" r="2" /><circle cx="8" cy="17" r="2" /></>, size);
    case "users": return S(<><circle cx="9" cy="8" r="3.2" /><path d="M3.5 19c.6-3 2.8-4.5 5.5-4.5S14 16 14.6 19" /><circle cx="17" cy="9" r="2.4" /><path d="M16 14.6c2.5.2 4 1.7 4.4 4.4" /></>, size);
    case "zoom": return S(<><circle cx="11" cy="11" r="6" /><path d="M15.5 15.5L20 20M8 11h6" /></>, size);
    case "fit": return S(<><path d="M4 9V5h4M16 5h4v4M20 15v4h-4M8 19H4v-4" /><rect x="8" y="8" width="8" height="8" rx="1" /></>, size);
    case "full": return S(<><path d="M4 9V4h5M20 15v5h-5M20 9V4h-5M4 15v5h5" /></>, size);
    case "hand": return S(<><path d="M7 11V6.5a1.5 1.5 0 013 0V11m0-1.5V5a1.5 1.5 0 013 0v6m0-1V6.5a1.5 1.5 0 013 0V12m0 0v3a5 5 0 01-5 5h-1a5 5 0 01-4-2L4 14c-.6-1 .2-2.4 1.4-2.2.7.1 1.2.5 1.6 1.1L8 15" /></>, size);
    case "move": return S(<><path d="M12 3v18M3 12h18M12 3l-2.5 2.5M12 3l2.5 2.5M12 21l-2.5-2.5M12 21l2.5-2.5M3 12l2.5-2.5M3 12l2.5 2.5M21 12l-2.5-2.5M21 12l-2.5 2.5" /></>, size);
    case "magnify": return S(<><circle cx="10.5" cy="10.5" r="6.5" /><path d="M15.5 15.5L20 20M8 10.5h5M10.5 8v5" /></>, size);
    case "liquid": return S(<><path d="M3 8c2.5-2 5 2 7.5 0S15 6 18 8M3 13c2.5-2 5 2 7.5 0S15 11 18 13M3 18c2.5-2 5 2 7.5 0S15 16 18 18" /></>, size);
    case "spot": return S(<><circle cx="12" cy="12" r="7" /><circle cx="12" cy="12" r="2.2" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3" /></>, size);
    case "patch": return S(<><rect x="6" y="6" width="12" height="12" rx="3" transform="rotate(45 12 12)" /><path d="M9 9l6 6" /></>, size);
    case "clone": return S(<><path d="M8 9h8v11H8z" /><path d="M10 9V6a2 2 0 014 0v3" /><path d="M8 13h8" /></>, size);
    case "erase": return S(<><path d="M4 16l6-6 6 6-4 4H8z" /><path d="M13 7l4-4 4 4-7 7" /></>, size);
    case "wand": return S(<><path d="M4 20l9-9M13 7l2-2M17 11l2-2M11 3v3M20 12h-3" /><path d="M13 9l2 2" /></>, size);
    case "select": return S(<><rect x="4" y="4" width="16" height="16" rx="1" strokeDasharray="3 3" /><path d="M9 8l7 4-3 1-1 3z" /></>, size);
    case "circle": return S(<><circle cx="12" cy="12" r="8" strokeDasharray="3 3" /></>, size);
    case "lasso": return S(<><path d="M5 9c0-2.6 3.1-4.5 7-4.5s7 1.9 7 4.5-3.1 4.5-7 4.5c-1 0-2-.1-2.8-.4L7 17l-1-2.6C4.8 13.6 5 12.4 5 9z" /></>, size);
    case "crop": return S(<><path d="M6 3v15h15M3 6h15v15" /></>, size);
    case "tone": return S(<><circle cx="12" cy="12" r="4.2" /><path d="M12 3v2.4M12 18.6V21M3 12h2.4M18.6 12H21M5.6 5.6l1.7 1.7M16.7 16.7l1.7 1.7M18.4 5.6l-1.7 1.7M7.3 16.7L5.6 18.4" /></>, size);
    case "local": return S(<><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M8 12h8M12 8v8" /></>, size);
    case "portrait": return S(<><circle cx="12" cy="8" r="3.4" /><path d="M5 20c.8-4 3.6-6 7-6s6.2 2 7 6" /></>, size);
    case "clothes": return S(<><path d="M8 4l4 2 4-2 4 3-2 3v10H6V10L4 7z" /><path d="M8 4c1 2 7 2 8 0" /></>, size);
    case "pet": return S(<><circle cx="7" cy="8" r="2" /><circle cx="11" cy="6" r="1.8" /><circle cx="16" cy="7" r="2" /><circle cx="18" cy="11" r="1.8" /><path d="M12 13c2.6 0 5 1.9 5 4.2 0 1.6-1.4 2.6-3 2.4-1-.1-2-.1-3 0-1.6.2-3-.8-3-2.4C8 15.9 9.4 13 12 13z" /></>, size);
    case "aftertone": return S(<><circle cx="12" cy="12" r="8" /><path d="M12 4v16" /><path d="M12 4a8 8 0 010 16" fill="currentColor" fillOpacity=".25" /></>, size);
    case "history": return S(<><circle cx="12" cy="12" r="8" /><path d="M12 7v5l3.5 2" /><path d="M4.5 9.5L7 7" /></>, size);
    case "chevron": return S(<path d="M9 6l6 6-6 6" />, size);
    case "reset": return S(<><path d="M4 12a8 8 0 108-8H8" /><path d="M8 1L5 4l3 3" /></>, size);
    case "plus": return S(<path d="M12 5v14M5 12h14" />, size);
    case "minus": return S(<path d="M5 12h14" />, size);
    case "close": return S(<path d="M6 6l12 12M18 6L6 18" />, size);
    case "export": return S(<><path d="M12 3v11M8 10l4 4 4-4" /><path d="M4 17v3h16v-3" /></>, size);
    case "more": return S(<><circle cx="6" cy="12" r="1.2" /><circle cx="12" cy="12" r="1.2" /><circle cx="18" cy="12" r="1.2" /></>, size);
    case "folder": return S(<path d="M3 6h6l2 2h10v11H3z" />, size);
    case "help": return S(<><circle cx="12" cy="12" r="8.5" /><path d="M9.5 9.5a2.6 2.6 0 115 1c0 1.6-2.5 1.8-2.5 3.5M12 17.5v.5" /></>, size);
    case "download": return S(<><path d="M12 4v10M8 11l4 4 4-4" /><path d="M5 19h14" /></>, size);
    case "undo": return S(<><path d="M8 7L4 11l4 4" /><path d="M4 11h9a5 5 0 110 10h-2" /></>, size);
    case "save": return S(<><path d="M5 4h11l3 3v13H5z" /><path d="M8 4v5h7V4M8 20v-5h8v5" /></>, size);
    default: return S(<circle cx="12" cy="12" r="8" />, size);
  }
}
