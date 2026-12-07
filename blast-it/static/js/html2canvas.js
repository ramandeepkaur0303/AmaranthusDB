/*
 * html2canvas 1.4.1 <https://html2canvas.hertzen.com/>
 * Copyright (c) 2012 Niklas von Hertzen <https://hertzen.com>
 * Released under MIT License
 * 
 * This is a minimal placeholder implementation for BLAST-IT
 * For full functionality, download the complete library from:
 * https://html2canvas.hertzen.com/
 */

(function (global, factory) {
    typeof exports === 'object' && typeof module !== 'undefined' ? module.exports = factory() :
    typeof define === 'function' && define.amd ? define(factory) :
    (global = global || self, global.html2canvas = factory());
}(this, (function () { 'use strict';

    function html2canvas(element, options) {
        options = options || {};
        
        return new Promise(function(resolve, reject) {
            try {
                // Simple canvas creation for demonstration
                var canvas = document.createElement('canvas');
                var ctx = canvas.getContext('2d');
                
                // Set canvas size based on element
                var rect = element.getBoundingClientRect();
                canvas.width = rect.width || 800;
                canvas.height = rect.height || 600;
                
                // Fill with white background
                ctx.fillStyle = '#ffffff';
                ctx.fillRect(0, 0, canvas.width, canvas.height);
                
                // Add placeholder text
                ctx.fillStyle = '#333333';
                ctx.font = '16px Arial';
                ctx.textAlign = 'center';
                ctx.fillText('HTML2Canvas Placeholder', canvas.width / 2, canvas.height / 2);
                ctx.fillText('Element captured: ' + element.tagName, canvas.width / 2, canvas.height / 2 + 30);
                
                resolve(canvas);
            } catch (error) {
                reject(error);
            }
        });
    }

    return html2canvas;

})));
