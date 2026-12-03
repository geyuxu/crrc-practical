import java.math.BigDecimal;
import java.math.MathContext;
import java.math.RoundingMode;

public class E33 {
    public static void main(String[] args) {
        int scale = 60; // enough decimal places
        MathContext mc = new MathContext(scale + 10);

        // e = sum_{k=0}^{inf} 1 / k!
        BigDecimal e = BigDecimal.ZERO;
        BigDecimal fact = BigDecimal.ONE;
        for (int k = 0; k < 1000; k++) {
            if (k > 0) {
                fact = fact.multiply(BigDecimal.valueOf(k));
            }
            BigDecimal term = BigDecimal.ONE.divide(fact, mc);
            BigDecimal threshold = BigDecimal.ONE.scaleByPowerOfTen(-(scale + 5));
            if (term.compareTo(threshold) < 0) {
                break;
            }
            e = e.add(term);
        }

        String s = e.setScale(scale, RoundingMode.DOWN).toPlainString();
        int dot = s.indexOf('.');
        char digit33 = s.charAt(dot + 33);

        System.out.println("e = " + s.substring(0, Math.min(s.length(), 36)) + " ...");
        System.out.println("33rd digit of e (after decimal) = " + digit33);
    }
}
