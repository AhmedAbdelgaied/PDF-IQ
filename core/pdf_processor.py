import os
import subprocess
import fitz  # PyMuPDF
from PyQt6.QtGui import QImage

class PDFProcessor:
    @staticmethod
    def render_page(pdf_path: str, page_num: int, max_size: int = 800) -> QImage:
        """
        Renders a specific page of a PDF to a QImage for preview.
        """
        try:
            doc = fitz.open(pdf_path)
            if page_num < 0 or page_num >= len(doc):
                return None
                
            page = doc.load_page(page_num)
            
            # Zoom factor to ensure good quality but not too huge
            zoom = max_size / max(page.rect.width, page.rect.height)
            matrix = fitz.Matrix(zoom, zoom)
            
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            
            # Convert fitz pixmap to QImage
            # fitz provides raw pixels in RGB or RGBA format
            fmt = QImage.Format.Format_RGB888
            qimg = QImage(pix.samples, pix.width, pix.height, pix.stride, fmt)
            
            # Important: copy the image to detach it from the pixmap memory
            return qimg.copy()
        except Exception as e:
            print(f"Error rendering page: {e}")
            return None

    @staticmethod
    def get_info(pdf_path: str) -> dict:
        """
        Extract basic info about the PDF.
        """
        try:
            doc = fitz.open(pdf_path)
            info = {
                "pages": len(doc),
                "metadata": doc.metadata,
                "size_bytes": os.path.getsize(pdf_path)
            }
            doc.close()
            return info
        except Exception as e:
            print(f"Error getting PDF info: {e}")
            return None

    @staticmethod
    def compress_pdf_ghostscript(input_path: str, output_path: str, settings: dict or str = "screen") -> bool:
        """
        Compresses a PDF using Ghostscript via subprocess.
        settings can be:
        - a string (preset: screen, ebook, printer, prepress, default)
        - a dict containing advanced parameters
        """
        # Determine the Ghostscript executable (Windows usually gswin64c or gswin32c)
        gs_cmd = "gswin64c" if os.name == "nt" else "gs"
        
        args = [
            gs_cmd,
            "-sDEVICE=pdfwrite",
            "-dNOPAUSE",
            "-dQUIET",
            "-dBATCH",
            f"-sOutputFile={output_path}"
        ]

        if isinstance(settings, str):
            # Mapping presets to Ghostscript's dPDFSETTINGS
            gs_presets = {
                "screen": "/screen",      # 72 dpi (lowest size)
                "ebook": "/ebook",        # 150 dpi
                "printer": "/printer",    # 300 dpi
                "prepress": "/prepress",  # 300 dpi + color preservation
                "default": "/default"     # Useful for generic compression
            }
            setting = gs_presets.get(settings.lower(), "/screen")
            args.extend([
                "-dCompatibilityLevel=1.4",
                f"-dPDFSETTINGS={setting}"
            ])
            ps_params = []
        else:
            # Dictionary of advanced settings
            compat = settings.get("compatibility_level", "1.4")
            args.append(f"-dCompatibilityLevel={compat}")
            
            # Color Conversion Strategy
            color_space = settings.get("color_space", "Keep Original")
            if color_space == "Grayscale":
                args.extend(["-sColorConversionStrategy=Gray", "-dProcessColorModel=/DeviceGray"])
            elif color_space == "RGB":
                args.extend(["-sColorConversionStrategy=RGB", "-dProcessColorModel=/DeviceRGB"])
            elif color_space == "CMYK":
                args.extend(["-sColorConversionStrategy=CMYK", "-dProcessColorModel=/DeviceCMYK"])
            else:
                args.append("-sColorConversionStrategy=LeaveColorUnchanged")
                
            # DPI and Downsampling Options
            threshold = settings.get("downsample_threshold", 1.0)
            
            # Color Images
            color_ds = settings.get("color_downsample_type", "Bicubic")
            if color_ds != "None":
                args.append("-dDownsampleColorImages=true")
                args.append(f"-dColorImageDownsampleType=/{color_ds}")
                args.append(f"-dColorImageResolution={settings.get('color_resolution', 150)}")
                args.append(f"-dColorImageDownsampleThreshold={threshold}")
            else:
                args.append("-dDownsampleColorImages=false")
                
            # Gray Images
            gray_ds = settings.get("gray_downsample_type", "Bicubic")
            if gray_ds != "None":
                args.append("-dDownsampleGrayImages=true")
                args.append(f"-dGrayImageDownsampleType=/{gray_ds}")
                args.append(f"-dGrayImageResolution={settings.get('gray_resolution', 150)}")
                args.append(f"-dGrayImageDownsampleThreshold={threshold}")
            else:
                args.append("-dDownsampleGrayImages=false")
                
            # Mono Images
            mono_ds = settings.get("mono_downsample_type", "Bicubic")
            if mono_ds != "None":
                args.append("-dDownsampleMonoImages=true")
                args.append(f"-dMonoImageDownsampleType=/{mono_ds}")
                args.append(f"-dMonoImageResolution={settings.get('mono_resolution', 300)}")
                args.append(f"-dMonoImageDownsampleThreshold={threshold}")
            else:
                args.append("-dDownsampleMonoImages=false")

            # PostScript Distiller parameters for image compression filters
            ps_params = []
            jpeg_quality = settings.get("jpeg_quality", 75)
            # Map quality 1-100 to QFactor 2.4-0.1
            q_factor = round(2.4 - (jpeg_quality - 1) * 2.3 / 99, 4)
            
            # Color Compression
            color_comp = settings.get("color_compression", "Auto")
            if color_comp == "JPEG":
                ps_params.append("/AutoFilterColorImages false")
                ps_params.append("/ColorImageFilter /DCTEncode")
                ps_params.append(f"/ColorImageDict << /QFactor {q_factor} /Blend 1 >>")
            elif color_comp == "Flate":
                ps_params.append("/AutoFilterColorImages false")
                ps_params.append("/ColorImageFilter /FlateEncode")
            else: # Auto
                ps_params.append("/AutoFilterColorImages true")
                ps_params.append("/ColorImageFilter /DCTEncode")
                ps_params.append(f"/ColorImageDict << /QFactor {q_factor} /Blend 1 >>")
                
            # Gray Compression
            gray_comp = settings.get("gray_compression", "Auto")
            if gray_comp == "JPEG":
                ps_params.append("/AutoFilterGrayImages false")
                ps_params.append("/GrayImageFilter /DCTEncode")
                ps_params.append(f"/GrayImageDict << /QFactor {q_factor} /Blend 1 >>")
            elif gray_comp == "Flate":
                ps_params.append("/AutoFilterGrayImages false")
                ps_params.append("/GrayImageFilter /FlateEncode")
            else: # Auto
                ps_params.append("/AutoFilterGrayImages true")
                ps_params.append("/GrayImageFilter /DCTEncode")
                ps_params.append(f"/GrayImageDict << /QFactor {q_factor} /Blend 1 >>")
                
            # Mono Compression
            mono_comp = settings.get("mono_compression", "CCITT Group 4")
            if mono_comp == "CCITT Group 4":
                ps_params.append("/AutoFilterMonoImages false")
                ps_params.append("/MonoImageFilter /CCITTFaxEncode")
                ps_params.append("/MonoImageDict << /K -1 >>")
            elif mono_comp == "Flate":
                ps_params.append("/AutoFilterMonoImages false")
                ps_params.append("/MonoImageFilter /FlateEncode")
            elif mono_comp == "RunLength":
                ps_params.append("/AutoFilterMonoImages false")
                ps_params.append("/MonoImageFilter /RunLengthEncode")

        if ps_params:
            ps_cmd = "<< " + " ".join(ps_params) + " >> setdistillerparams"
            args.extend(["-c", ps_cmd, "-f", input_path])
        else:
            args.append(input_path)
        
        try:
            # We use creationflags on Windows to hide the console window if running from a GUI
            creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            
            process = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=creationflags
            )
            stdout, stderr = process.communicate()
            
            if process.returncode == 0:
                return True
            else:
                print(f"Ghostscript Error: {stderr.decode('utf-8', errors='ignore')}")
                return False
        except FileNotFoundError:
            print("Ghostscript not found. Please install Ghostscript and ensure it's in the system PATH.")
            return False
        except Exception as e:
            print(f"Compression error: {e}")
            return False

    @staticmethod
    def get_compressed_preview(pdf_path: str, settings: dict or str, page_num: int = 0, max_size: int = 800) -> QImage:
        """
        Extracts a single page, compresses it with the given settings,
        and renders it as a QImage for previewing compression artifacts.
        """
        import tempfile
        temp_dir = tempfile.gettempdir()
        temp_original = os.path.join(temp_dir, "preview_orig.pdf")
        temp_compressed = os.path.join(temp_dir, "preview_comp.pdf")
        
        # Clean up old temp files if they exist
        for p in [temp_original, temp_compressed]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except:
                    pass
                    
        try:
            # Step 1: Extract the page using PyMuPDF
            doc = fitz.open(pdf_path)
            if page_num < 0 or page_num >= len(doc):
                doc.close()
                return None
            
            new_doc = fitz.open()
            new_doc.insert_pdf(doc, from_page=page_num, to_page=page_num)
            new_doc.save(temp_original)
            new_doc.close()
            doc.close()
            
            # Step 2: Compress the extracted page PDF
            success = PDFProcessor.compress_pdf_ghostscript(temp_original, temp_compressed, settings)
            if not success or not os.path.exists(temp_compressed):
                return None
                
            # Step 3: Render the compressed page PDF
            qimg = PDFProcessor.render_page(temp_compressed, 0, max_size=max_size)
            
            # Clean up
            for p in [temp_original, temp_compressed]:
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except:
                        pass
                        
            return qimg
        except Exception as e:
            print(f"Error generating compressed preview: {e}")
            return None
