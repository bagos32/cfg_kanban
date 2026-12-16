/* Explicit numeric entry only. No key listeners, identity lookup, writes or eval. */
(function (root) {
    'use strict';
    var MAX_LENGTH = 140;
    function parse(raw) {
        var value = String(raw === null || raw === undefined ? '' : raw).trim();
        var match = /^(\+)?([0-9]+(?:\.[0-9]+)?|\.[0-9]+)$/.exec(value);
        if (!match) { return null; }
        var text = match[2].charAt(0) === '.' ? '0' + match[2] : match[2];
        if (text.length > MAX_LENGTH) { return null; }
        var parts = text.split('.');
        return {additive: Boolean(match[1]), text: text, whole: parts[0], fraction: parts[1] || ''};
    }
    function zeros(count) { return new Array(count + 1).join('0'); }
    function addDigits(a, b) {
        var i = a.length - 1, j = b.length - 1, carry = 0, result = '';
        while (i >= 0 || j >= 0 || carry) {
            var sum = (i >= 0 ? a.charCodeAt(i--) - 48 : 0) + (j >= 0 ? b.charCodeAt(j--) - 48 : 0) + carry;
            result = String(sum % 10) + result; carry = Math.floor(sum / 10);
        }
        return result.replace(/^0+(?=[0-9])/, '') || '0';
    }
    function apply(current, raw) {
        var next = parse(raw);
        if (!next) { throw new Error('Scan a plain non-negative number or +number.'); }
        if (!next.additive) { return next.text; }
        var existing = String(current === null || current === undefined ? '' : current).trim();
        var base = parse(existing || '0');
        if (!base || base.additive) { throw new Error('Cannot add to a non-numeric value. Scan a plain number first.'); }
        var places = Math.max(base.fraction.length, next.fraction.length);
        var a = base.whole + base.fraction + zeros(places - base.fraction.length);
        var b = next.whole + next.fraction + zeros(places - next.fraction.length);
        var digits = addDigits(a, b);
        if (digits.length <= places) { digits = zeros(places + 1 - digits.length) + digits; }
        var whole = places ? digits.slice(0, -places) : digits;
        var fraction = places ? digits.slice(-places).replace(/0+$/, '') : '';
        // A textual serial boundary can have deliberate leading-zero padding.
        if (base.whole.length > 1 && base.whole.charAt(0) === '0' && whole.length < base.whole.length) {
            whole = zeros(base.whole.length - whole.length) + whole;
        }
        var result = whole + (fraction ? '.' + fraction : '');
        if (result.length > MAX_LENGTH) { throw new Error('The resulting number is too long.'); }
        return result;
    }
    var api = {parse: parse, apply: apply};
    root.CFGNumberInput = api;
    if (typeof module !== 'undefined') { module.exports = api; }
}(typeof window !== 'undefined' ? window : globalThis));
