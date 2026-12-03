// Local Node bridge: raw RGBA on stdin, genuine libdepixelize SVG on stdout.
import { depixelizeImage } from 'libdepixelize-wasm/node';

const [widthText, heightText, optimizeText] = process.argv.slice(2);
const width = Number(widthText);
const height = Number(heightText);
if (!Number.isSafeInteger(width) || width < 1 ||
    !Number.isSafeInteger(height) || height < 1) {
  throw new Error('Expected positive integer width and height');
}
const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const bytes = Buffer.concat(chunks);
if (bytes.length !== width * height * 4) throw new Error('RGBA byte count mismatch');
const data = new Uint8ClampedArray(bytes.buffer, bytes.byteOffset, bytes.byteLength);
const result = await depixelizeImage({ data, width, height }, {
  method: 'splines',
  curvesMultiplier: 1.0,
  islandsWeight: 5,
  sparsePixelsMultiplier: 1.0,
  sparsePixelsRadius: 4,
  optimize: optimizeText === 'true',
});
process.stdout.write(result.svg);
