import React from "react";
import type { ImageInfo } from "../api/types";
import { Icon } from "./Icon";

export function Filmstrip({
  images, active, onSelect, onImport,
}: {
  images: ImageInfo[];
  active: string | null;
  onSelect: (id: string) => void;
  onImport: () => void;
}) {
  const add = () => onImport();
  return (
    <div className="filmstrip">
      {images.map((img) => (
        <div key={img.id} className={`film-item ${active === img.id ? "active" : ""}`}
             onClick={() => onSelect(img.id)} title={`${img.name} ${img.width}×${img.height}`}>
          <img src={img.thumb} alt={img.name} draggable={false} />
          {img.raw && <span className="raw-badge">RAW</span>}
          <div className="fname">{img.name}</div>
        </div>
      ))}
      <button className="film-add" onClick={add} title="导入图片">
        <Icon name="plus" size={20} />
      </button>
    </div>
  );
}
