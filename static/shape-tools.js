/**
 * ShapeTools - Reusable shape drawing and manipulation library
 * Provides shape creation, editing, resizing, and polygon point collection
 * 
 * Usage:
 *   const shapeTools = new ShapeTools(canvasElement, options);
 *   shapeTools.enableDrawing(saveCallback);
 *   shapeTools.enableManipulation(updateCallback, deleteCallback);
 */

class ShapeTools {
  constructor(canvasElement, options = {}) {
    this.canvas = canvasElement;
    this.options = {
      minSize: 20,
      gridSnap: 1,
      gripSize: 8,
      ...options
    };
    this.state = {
      drawMode: null,
      drawStart: null,
      drawPoints: [],
      selectedShapeId: null,
      manipulating: null,
      zoom: 1,
      modelX: (px) => px - 50000,
      modelY: (py) => py - 50000,
      planeX: (mx) => mx + 50000,
      planeY: (my) => my + 50000
    };
  }

  /**
   * Set coordinate conversion functions
   */
  setCoordinateConverters(modelX, modelY, planeX, planeY) {
    this.state.modelX = modelX;
    this.state.modelY = modelY;
    this.state.planeX = planeX;
    this.state.planeY = planeY;
  }

  /**
   * Set zoom level for coordinate calculations
   */
  setZoom(zoom) {
    this.state.zoom = zoom;
  }

  /**
   * Get current drawing state
   */
  getState() {
    return { ...this.state };
  }

  /**
   * Get canvas point from mouse/pointer event
   */
  canvasPointFromEvent(event) {
    const wrap = this.canvas.parentElement;
    const rect = wrap.getBoundingClientRect();
    return {
      x: wrap.scrollLeft + (event.clientX - rect.left),
      y: wrap.scrollTop + (event.clientY - rect.top)
    };
  }

  /**
   * Create DOM element for shape with manipulation handles
   */
  createShapeElement(shape, isSelected) {
    const elem = document.createElement("div");
    elem.className = `shape-element ${isSelected ? "selected" : ""}`;
    elem.style.left = `${this.state.planeX(shape.x)}px`;
    elem.style.top = `${this.state.planeY(shape.y)}px`;
    elem.style.width = `${shape.width}px`;
    elem.style.height = `${shape.height}px`;
    elem.style.position = "absolute";
    elem.style.zIndex = shape.z_index || 0;
    elem.style.cursor = "move";
    elem.dataset.shapeId = shape.id;

    // Apply shape-specific styling
    if (shape.shape_type === "rectangle") {
      elem.style.border = `${shape.stroke_width}px solid ${shape.color}`;
      elem.style.background = shape.fill_color;
      elem.style.borderRadius = "4px";
    } else if (shape.shape_type === "ellipse") {
      elem.style.border = `${shape.stroke_width}px solid ${shape.color}`;
      elem.style.background = shape.fill_color;
      elem.style.borderRadius = "50%";
    } else if (shape.shape_type === "textbox") {
      elem.style.border = `${shape.stroke_width}px dashed ${shape.color}`;
      elem.style.background = shape.fill_color;
      elem.style.display = "flex";
      elem.style.alignItems = "center";
      elem.style.justifyContent = "center";
      elem.style.color = shape.color;
      elem.style.padding = "8px";
      elem.style.overflow = "hidden";
      elem.style.whiteSpace = "pre-wrap";
      elem.textContent = shape.text_content;
    } else if (shape.shape_type === "polygon") {
      const points = shape.polygon_points || [];
      if (points.length > 0) {
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("width", shape.width);
        svg.setAttribute("height", shape.height);
        svg.setAttribute("style", "position:absolute;top:0;left:0;");
        const polygon = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
        polygon.setAttribute("points", points.map(p => `${p[0]},${p[1]}`).join(" "));
        polygon.setAttribute("fill", shape.fill_color);
        polygon.setAttribute("stroke", shape.color);
        polygon.setAttribute("stroke-width", shape.stroke_width);
        svg.appendChild(polygon);
        elem.appendChild(svg);
      }
    }

    return elem;
  }

  /**
   * Add resize/move grips to a shape element
   */
  addGrips(elem, shape, onManipulate) {
    const gripPositions = [
      { class: "grip-nw", style: "top:0;left:0;cursor:nwse-resize;" },
      { class: "grip-n", style: "top:0;left:50%;transform:translateX(-50%);cursor:ns-resize;" },
      { class: "grip-ne", style: "top:0;right:0;cursor:nesw-resize;" },
      { class: "grip-w", style: "top:50%;left:0;transform:translateY(-50%);cursor:ew-resize;" },
      { class: "grip-e", style: "top:50%;right:0;transform:translateY(-50%);cursor:ew-resize;" },
      { class: "grip-sw", style: "bottom:0;left:0;cursor:nesw-resize;" },
      { class: "grip-s", style: "bottom:0;left:50%;transform:translateX(-50%);cursor:ns-resize;" },
      { class: "grip-se", style: "bottom:0;right:0;cursor:nwse-resize;" }
    ];

    gripPositions.forEach(grip => {
      const gripEl = document.createElement("div");
      gripEl.className = `shape-grip ${grip.class}`;
      gripEl.style.cssText = `${grip.style}position:absolute;width:${this.options.gripSize}px;height:${this.options.gripSize}px;background:#14a4ab;border:1px solid #fff;pointer-events:auto;`;
      elem.appendChild(gripEl);

      gripEl.addEventListener("pointerdown", (e) => {
        e.stopPropagation();
        onManipulate({ type: "resize", grip: grip.class, shape, event: e });
      });
    });

    // Move handle (entire element)
    elem.addEventListener("pointerdown", (e) => {
      if (e.target === elem || e.target.classList.contains("shape-element")) {
        e.preventDefault();
        onManipulate({ type: "move", shape, event: e });
      }
    });
  }

  /**
   * Start drawing mode for a shape type
   */
  startDraw(type, callback) {
    this.state.drawMode = type;
    this.state.drawPoints = [];
    this.state.selectedShapeId = null;
    if (callback) callback({ drawMode: type });
  }

  /**
   * Cancel drawing mode
   */
  cancelDraw(callback) {
    this.state.drawMode = null;
    this.state.drawStart = null;
    this.state.drawPoints = [];
    if (callback) callback({ drawMode: null });
  }

  /**
   * Create preview element while dragging
   */
  createPreviewElement(startPoint, currentPoint) {
    const preview = document.createElement("div");
    preview.className = "draw-preview";
    preview.style.position = "absolute";
    preview.style.left = `${Math.min(startPoint.x, currentPoint.x)}px`;
    preview.style.top = `${Math.min(startPoint.y, currentPoint.y)}px`;
    preview.style.width = `${Math.abs(currentPoint.x - startPoint.x)}px`;
    preview.style.height = `${Math.abs(currentPoint.y - startPoint.y)}px`;
    preview.style.border = "2px dashed #14a4ab";
    preview.style.zIndex = "1000";
    preview.style.pointerEvents = "none";

    if (this.state.drawMode === "ellipse") {
      preview.style.borderRadius = "50%";
    }

    return preview;
  }

  /**
   * Convert shape dimensions from plane to model coordinates
   */
  shapeToModel(shape) {
    return {
      x: this.state.modelX(Math.min(shape.x1, shape.x2)),
      y: this.state.modelY(Math.min(shape.y1, shape.y2)),
      width: Math.abs(shape.x2 - shape.x1),
      height: Math.abs(shape.y2 - shape.y1)
    };
  }

  /**
   * Render polygon control points for editing
   */
  renderPolygonEditor(container, points, onPointChange) {
    const editor = document.createElement("div");
    editor.className = "polygon-editor";
    editor.style.cssText = "position:absolute;pointer-events:all;";

    points.forEach((point, idx) => {
      const pointEl = document.createElement("div");
      pointEl.className = "polygon-point";
      pointEl.style.cssText = `
        position:absolute;
        left:${point[0] - 5}px;
        top:${point[1] - 5}px;
        width:10px;
        height:10px;
        background:#14a4ab;
        border:2px solid #fff;
        border-radius:50%;
        cursor:move;
        pointer-events:all;
      `;

      pointEl.addEventListener("pointerdown", (e) => {
        e.stopPropagation();
        onPointChange({ type: "pointMove", index: idx, event: e });
      });

      editor.appendChild(pointEl);
    });

    return editor;
  }

  /**
   * Get sizing information for a resize grip
   */
  getGripResize(gripClass, currentX, currentY, baseWidth, baseHeight, baseX, baseY) {
    const isLeft = gripClass.includes("w");
    const isRight = gripClass.includes("e");
    const isTop = gripClass.includes("n");
    const isBottom = gripClass.includes("s");

    return {
      x: isLeft ? currentX : baseX,
      y: isTop ? currentY : baseY,
      width: baseWidth + (isRight ? currentX : isLeft ? -currentX : 0),
      height: baseHeight + (isBottom ? currentY : isTop ? -currentY : 0)
    };
  }
}

// Export for both module and global contexts
if (typeof module !== "undefined" && module.exports) {
  module.exports = ShapeTools;
}
