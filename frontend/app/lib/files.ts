type FileDescription = { type: string; size: number };

// Check browser metadata only; FastAPI validates actual bytes and business content.
export function validateFiles(files: FileDescription[]): string | null {
    if (files.some((file) => !/^(image\/(png|jpeg|webp)|audio\/(mpeg|mp3|mp4|x-m4a|ogg|wav|x-wav|webm))(;.*)?$/.test(file.type))) {
        return "Adjunta imágenes PNG, JPEG o WebP, o audios compatibles.";
    }
    if (files.some((file) => file.size === 0)) return "El archivo está vacío. Selecciona una imagen o un audio válido.";
    if (files.length > 4 || files.reduce((sum, file) => sum + file.size, 0) > 18 * 1048576) return "Puedes adjuntar hasta 4 archivos y 18 MB en total.";
    if (files.some((file) => file.type.startsWith("image/") && file.size > 10 * 1048576)) return "Cada imagen admite hasta 10 MB.";
    return null;
}
