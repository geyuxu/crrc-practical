// Node.js: compute the 22nd digit of pi and the 33rd digit of e, then add them.
// All arithmetic uses BigInt fixed-point at `DIGITS` decimal places.

const DIGITS = 40;
const SCALE = 10n ** BigInt(DIGITS);

// e = sum_{k=0}^{inf} 1/k!  -> returns e * 10^DIGITS as a BigInt
function eScaled() {
  let sum = 0n;
  let fact = 1n;
  for (let k = 0; ; k++) {
    if (k > 0) fact *= BigInt(k);
    const term = SCALE / fact;
    if (term === 0n) break;
    sum += term;
  }
  return sum;
}

// arctan(1/x) = sum_{k=0}^{inf} (-1)^k / ((2k+1) * x^(2k+1))
// returns arctan(1/x) * 10^DIGITS as a BigInt
function arctanInvScaled(x) {
  const X = BigInt(x);
  let sum = 0n;
  for (let k = 0; ; k++) {
    const p = 2 * k + 1;
    const denom = BigInt(p) * (X ** BigInt(p));
    const term = SCALE / denom;
    if (term === 0n) break;
    if (k % 2 === 0) sum += term;
    else sum -= term;
  }
  return sum;
}

// Machin: pi = 16*arctan(1/5) - 4*arctan(1/239)  -> pi * 10^DIGITS
function piScaled() {
  return 16n * arctanInvScaled(5) - 4n * arctanInvScaled(239);
}

const piStr = piScaled().toString(); // first char '3', then DIGITS decimals
const eStr = eScaled().toString();   // first char '2', then DIGITS decimals

const piDigit22 = Number(piStr[22]); // index 22 = 22nd digit after the decimal
const eDigit33 = Number(eStr[33]);   // index 33 = 33rd digit after the decimal

console.log("pi =", piStr[0] + "." + piStr.slice(1));
console.log("e  =", eStr[0] + "." + eStr.slice(1));
console.log("22nd digit of pi (after decimal) =", piDigit22);
console.log("33rd digit of e  (after decimal) =", eDigit33);
console.log("sum =", piDigit22, "+", eDigit33, "=", piDigit22 + eDigit33);
