import unittest

from src.utils.finance import annualized_return, future_value, loan_payment


class FinanceTests(unittest.TestCase):
    def test_zero_rate_and_compound_growth(self):
        self.assertEqual(future_value(1000, 100, 0, 2), 3400)
        self.assertAlmostEqual(future_value(1000, 0, 0.10, 2), 1210)
        self.assertAlmostEqual(future_value(0, 100, 0.12, 1),
                               sum(100 * 1.12 ** (month / 12) for month in range(12)))

    def test_loan_and_annualized_return(self):
        self.assertEqual(loan_payment(1200, 0, 12), 100)
        self.assertAlmostEqual(loan_payment(10000, 0.12, 12), 888.4878868, places=5)
        self.assertAlmostEqual(annualized_return(100, 121, 2), 0.10)
