type Checkpoint = {question: string; answers: [string, string]; correct: 0 | 1; explanation: string};

export const checkpoints: Record<string, Checkpoint> = {
  "Build a budget that survives irregular spending": {
    question: "An insurance premium of ₹24,000 is paid once a year. What amount belongs in the monthly budget?",
    answers: ["₹24,000 every month", "₹2,000 every month"],
    correct: 1,
    explanation: "Dividing the annual bill by 12 lets you set aside enough even when the payment is months away.",
  },
  "Emergency savings and net worth": {
    question: "What changes when a property valuation rises but your cash balances and expenses stay the same?",
    answers: ["Net worth can rise. Monthly cash flow stays the same.", "Monthly cash flow rises by the valuation gain."],
    correct: 0,
    explanation: "Net worth measures assets minus liabilities. A change in asset value does not produce monthly cash.",
  },
  "Credit cards, loans and repayment": {
    question: "What can happen when you extend the term on a loan at the same interest rate?",
    answers: ["A lower EMI always means a lower total cost.", "The monthly EMI can fall while total interest rises."],
    correct: 1,
    explanation: "Interest can accumulate over more months. Compare total repayment alongside the payment amount.",
  },
  "Insurance and retirement planning": {
    question: "Which retirement estimate accounts for changes in purchasing power?",
    answers: ["An estimate that adjusts expected expenses for inflation.", "An estimate that uses only today's expenses."],
    correct: 0,
    explanation: "Inflation changes the amount of rupees needed to buy the same goods and services in the future.",
  },
  "Goals, time horizon and asset allocation": {
    question: "Two funds have different names but the same largest holdings. Which check matters for diversification?",
    answers: ["How different the fund names are.", "How much their underlying investments overlap."],
    correct: 1,
    explanation: "Different labels can still represent similar exposure. Compare the actual holdings and asset classes.",
  },
  "Stocks, bonds and deposits": {
    question: "Which investment usually represents a loan to an issuer?",
    answers: ["A bond.", "A share of stock."],
    correct: 0,
    explanation: "Bondholders lend money to an issuer. Shareholders hold an ownership claim.",
  },
  "Mutual funds, ETFs and SIPs": {
    question: "Why can your return from a SIP differ from the fund's published CAGR?",
    answers: ["A SIP removes all exposure to changes in NAV.", "Each instalment buys units on a different date at its applicable NAV."],
    correct: 1,
    explanation: "Your contributions may be invested for different lengths of time. Fund CAGR measures a single start-to-end period.",
  },
  "Returns, inflation and benchmark comparisons": {
    question: "If prices rise at the same rate as your nominal investment return, what happens to purchasing power before fees and taxes?",
    answers: ["It is roughly unchanged.", "It rises by the full nominal return."],
    correct: 0,
    explanation: "Real return accounts for what the investment can buy after changes in prices.",
  },
  "Read forecasts and backtests": {
    question: "A model beats a baseline in its training set. What evidence would make the comparison more useful?",
    answers: ["Repeating the comparison on the same training rows.", "Testing both on a later period the model did not see."],
    correct: 1,
    explanation: "Data the model has not seen helps show how well the comparison holds outside training.",
  },
  "Find the rules for your tax year": {
    question: "What should you identify before applying an income tax rate?",
    answers: ["The tax year, income type and applicable regime.", "Only the total amount of income."],
    correct: 0,
    explanation: "The applicable rules and rates depend on the circumstances and the tax year.",
  },
  "TDS, tax credits and return reconciliation": {
    question: "What is a useful check before submitting a return?",
    answers: ["Assume withholding already settles your final liability.", "Compare your own records with the withholding and transactions reported."],
    correct: 1,
    explanation: "Withholding is a credit towards tax liability. Reconciling records helps identify missing or mismatched information.",
  },
  "Capital gains and investment records": {
    question: "Which records help determine the tax treatment of a sale?",
    answers: ["Purchase and sale dates, amounts and eligible costs.", "Only the proceeds paid into your bank account."],
    correct: 0,
    explanation: "Date and cost information help establish the holding period and the gain or loss.",
  },
  "GST-inclusive and exclusive prices": {
    question: "How do you find the base amount when an invoice price already includes GST?",
    answers: ["Multiply the price by one plus the rate.", "Divide the price by one plus the rate."],
    correct: 1,
    explanation: "The total equals the base multiplied by one plus the rate, so division reverses the calculation.",
  },
  "Account security, KYC and red flags": {
    question: "Someone claiming to be a broker asks you to transfer money to a personal account. How should you respond?",
    answers: ["Pause and verify the firm using official contact details.", "Transfer the money to preserve the offer."],
    correct: 0,
    explanation: "Independent verification helps protect you when an unexpected message asks for money or sensitive information.",
  },
};
