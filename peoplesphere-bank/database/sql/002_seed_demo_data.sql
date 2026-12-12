-- Repeatable synthetic seed data for local development and ETL/API testing.
-- All references begin with DEMO- or SYNTH-; no real customer data is used.
WHENEVER SQLERROR EXIT SQL.SQLCODE

MERGE INTO party t USING (
    SELECT 'SYNTH-PERSON-001' external_ref, 'PERSON' party_type FROM dual UNION ALL
    SELECT 'SYNTH-PERSON-002', 'PERSON' FROM dual UNION ALL
    SELECT 'SYNTH-PERSON-003', 'PERSON' FROM dual UNION ALL
    SELECT 'SYNTH-CORP-001', 'CORPORATE' FROM dual UNION ALL
    SELECT 'SYNTH-CORP-002', 'CORPORATE' FROM dual
) s ON (t.external_ref = s.external_ref)
WHEN NOT MATCHED THEN INSERT (party_type, external_ref, status)
VALUES (s.party_type, s.external_ref, 'ACTIVE');

MERGE INTO individual_profile t USING (
    SELECT 'SYNTH-PERSON-001' ref, 'Avery' first_name, 'Sample' last_name, DATE '1990-04-12' dob FROM dual UNION ALL
    SELECT 'SYNTH-PERSON-002', 'Jordan', 'Example', DATE '1985-09-23' FROM dual UNION ALL
    SELECT 'SYNTH-PERSON-003', 'Riley', 'Demo', DATE '1997-01-08' FROM dual
) s ON (t.party_id = (SELECT p.party_id FROM party p WHERE p.external_ref = s.ref))
WHEN NOT MATCHED THEN INSERT (party_id, first_name, last_name, date_of_birth)
VALUES ((SELECT p.party_id FROM party p WHERE p.external_ref = s.ref), s.first_name, s.last_name, s.dob);

MERGE INTO corporate_profile t USING (
    SELECT 'SYNTH-CORP-001' ref, 'Northwind Demo Holdings' legal_name, 'US' country_code FROM dual UNION ALL
    SELECT 'SYNTH-CORP-002', 'Contoso Sample Ventures', 'US' FROM dual
) s ON (t.party_id = (SELECT p.party_id FROM party p WHERE p.external_ref = s.ref))
WHEN NOT MATCHED THEN INSERT (party_id, legal_name, tax_identifier_token, country_code)
VALUES ((SELECT p.party_id FROM party p WHERE p.external_ref = s.ref), s.legal_name, 'SYNTH-TAX-TOKEN', s.country_code);

MERGE INTO party_address t USING (
    SELECT 'SYNTH-PERSON-001' ref, 'HOME' address_type, '100 Example Way' line_1, 'Sample City' city FROM dual UNION ALL
    SELECT 'SYNTH-PERSON-002', 'HOME', '200 Demo Avenue', 'Sample City' FROM dual UNION ALL
    SELECT 'SYNTH-CORP-001', 'BUSINESS', '300 Fictional Plaza', 'Example City' FROM dual
) s ON (t.party_id = (SELECT p.party_id FROM party p WHERE p.external_ref = s.ref) AND t.address_type = s.address_type AND t.line_1 = s.line_1)
WHEN NOT MATCHED THEN INSERT (party_id, address_type, line_1, city, region, postal_code, country_code, valid_from)
VALUES ((SELECT p.party_id FROM party p WHERE p.external_ref = s.ref), s.address_type, s.line_1, s.city, 'CA', '00000', 'US', TIMESTAMP '2026-12-01 09:00:00');

MERGE INTO branch t USING (
    SELECT 'DEMO-BR-001' branch_code, 'Sample Central' branch_name FROM dual UNION ALL
    SELECT 'DEMO-BR-002', 'Example West' FROM dual
) s ON (t.branch_code = s.branch_code)
WHEN NOT MATCHED THEN INSERT (branch_code, branch_name, country_code, status)
VALUES (s.branch_code, s.branch_name, 'US', 'ACTIVE');

MERGE INTO product t USING (
    SELECT 'DEMO-CHECKING' product_code, 'Demo Checking' product_name, 'RETAIL_BANKING' product_domain, 'USD' currency_code FROM dual UNION ALL
    SELECT 'DEMO-SAVINGS', 'Demo Savings', 'RETAIL_BANKING', 'USD' FROM dual UNION ALL
    SELECT 'DEMO-PERSONAL-LOAN', 'Demo Personal Loan', 'CREDIT_LOANS', 'USD' FROM dual UNION ALL
    SELECT 'DEMO-CORP-CASH', 'Demo Corporate Cash', 'CORPORATE_INVESTMENTS', 'USD' FROM dual UNION ALL
    SELECT 'DEMO-CLEARING', 'Synthetic Clearing Account', 'RETAIL_BANKING', 'USD' FROM dual
) s ON (t.product_code = s.product_code)
WHEN NOT MATCHED THEN INSERT (product_code, product_name, product_domain, currency_code, status)
VALUES (s.product_code, s.product_name, s.product_domain, s.currency_code, 'ACTIVE');

MERGE INTO financial_account t USING (
    SELECT 'ACC-DEMO-ALICE-CHK' account_ref, 'DEMO-CHECKING' product_code, 'DEMO-BR-001' branch_code, TIMESTAMP '2026-01-10 09:00:00' opened_at FROM dual UNION ALL
    SELECT 'ACC-DEMO-ALICE-SAV', 'DEMO-SAVINGS', 'DEMO-BR-001', TIMESTAMP '2026-01-10 09:15:00' FROM dual UNION ALL
    SELECT 'ACC-DEMO-BOB-CHK', 'DEMO-CHECKING', 'DEMO-BR-002', TIMESTAMP '2026-02-15 10:00:00' FROM dual UNION ALL
    SELECT 'ACC-DEMO-ALICE-LOAN', 'DEMO-PERSONAL-LOAN', 'DEMO-BR-001', TIMESTAMP '2026-06-01 10:00:00' FROM dual UNION ALL
    SELECT 'ACC-DEMO-NORTHWIND-CASH', 'DEMO-CORP-CASH', 'DEMO-BR-002', TIMESTAMP '2026-03-01 08:00:00' FROM dual UNION ALL
    SELECT 'ACC-DEMO-RILEY-CHK', 'DEMO-CHECKING', 'DEMO-BR-002', TIMESTAMP '2026-04-15 10:00:00' FROM dual UNION ALL
    SELECT 'ACC-DEMO-CLEARING', 'DEMO-CLEARING', 'DEMO-BR-002', TIMESTAMP '2026-01-01 00:00:00' FROM dual
) s ON (t.account_ref = s.account_ref)
WHEN NOT MATCHED THEN INSERT (account_ref, product_id, branch_id, currency_code, opened_at, status)
VALUES (s.account_ref,
        (SELECT p.product_id FROM product p WHERE p.product_code = s.product_code),
        (SELECT b.branch_id FROM branch b WHERE b.branch_code = s.branch_code),
        'USD', s.opened_at, 'OPEN');

MERGE INTO account_party_role t USING (
    SELECT 'ACC-DEMO-ALICE-CHK' account_ref, 'SYNTH-PERSON-001' party_ref, 'OWNER' role_code FROM dual UNION ALL
    SELECT 'ACC-DEMO-ALICE-SAV', 'SYNTH-PERSON-001', 'OWNER' FROM dual UNION ALL
    SELECT 'ACC-DEMO-BOB-CHK', 'SYNTH-PERSON-002', 'OWNER' FROM dual UNION ALL
    SELECT 'ACC-DEMO-ALICE-LOAN', 'SYNTH-PERSON-001', 'BORROWER' FROM dual UNION ALL
    SELECT 'ACC-DEMO-RILEY-CHK', 'SYNTH-PERSON-003', 'OWNER' FROM dual UNION ALL
    SELECT 'ACC-DEMO-NORTHWIND-CASH', 'SYNTH-CORP-001', 'OWNER' FROM dual
) s ON (t.account_id = (SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref)
        AND t.party_id = (SELECT p.party_id FROM party p WHERE p.external_ref = s.party_ref)
        AND t.role_code = s.role_code AND t.valid_from = TIMESTAMP '2026-01-01 00:00:00')
WHEN NOT MATCHED THEN INSERT (account_id, party_id, role_code, valid_from)
VALUES ((SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref),
        (SELECT p.party_id FROM party p WHERE p.external_ref = s.party_ref), s.role_code, TIMESTAMP '2026-01-01 00:00:00');

MERGE INTO deposit_account t USING (
    SELECT 'ACC-DEMO-ALICE-CHK' account_ref, 0.000000 interest_rate, 250.00 overdraft_limit FROM dual UNION ALL
    SELECT 'ACC-DEMO-ALICE-SAV', 0.015000, 0.00 FROM dual UNION ALL
    SELECT 'ACC-DEMO-BOB-CHK', 0.000000, 0.00 FROM dual UNION ALL
    SELECT 'ACC-DEMO-RILEY-CHK', 0.000000, 0.00 FROM dual
) s ON (t.account_id = (SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref))
WHEN NOT MATCHED THEN INSERT (account_id, interest_rate, overdraft_limit)
VALUES ((SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref), s.interest_rate, s.overdraft_limit);

MERGE INTO account_status_history t USING (
    SELECT 'ACC-DEMO-ALICE-CHK' account_ref FROM dual UNION ALL
    SELECT 'ACC-DEMO-ALICE-SAV' FROM dual UNION ALL
    SELECT 'ACC-DEMO-BOB-CHK' FROM dual UNION ALL
    SELECT 'ACC-DEMO-ALICE-LOAN' FROM dual UNION ALL
    SELECT 'ACC-DEMO-RILEY-CHK' FROM dual UNION ALL
    SELECT 'ACC-DEMO-NORTHWIND-CASH' FROM dual UNION ALL
    SELECT 'ACC-DEMO-CLEARING' FROM dual
) s ON (t.account_id = (SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref)
        AND t.status = 'OPEN' AND t.effective_at = TIMESTAMP '2026-01-01 00:00:00')
WHEN NOT MATCHED THEN INSERT (account_id, status, effective_at, reason_code)
VALUES ((SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref), 'OPEN', TIMESTAMP '2026-01-01 00:00:00', 'DEMO_OPEN');

MERGE INTO ledger_transaction t USING (
    SELECT 'TXN-DEMO-TRANSFER-001' transaction_ref, 'INTERNAL_TRANSFER' transaction_type, TIMESTAMP '2026-12-10 14:30:00' occurred_at FROM dual
) s ON (t.transaction_ref = s.transaction_ref)
WHEN NOT MATCHED THEN INSERT (transaction_ref, transaction_type, status, occurred_at)
VALUES (s.transaction_ref, s.transaction_type, 'POSTED', s.occurred_at);

MERGE INTO ledger_entry t USING (
    SELECT 'TXN-DEMO-TRANSFER-001' transaction_ref, 'ACC-DEMO-ALICE-CHK' account_ref, 'D' entry_side, 125.00 amount FROM dual UNION ALL
    SELECT 'TXN-DEMO-TRANSFER-001', 'ACC-DEMO-ALICE-SAV', 'C', 125.00 FROM dual
) s ON (t.transaction_id = (SELECT x.transaction_id FROM ledger_transaction x WHERE x.transaction_ref = s.transaction_ref)
        AND t.account_id = (SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref)
        AND t.entry_side = s.entry_side)
WHEN NOT MATCHED THEN INSERT (transaction_id, account_id, entry_side, amount, currency_code)
VALUES ((SELECT x.transaction_id FROM ledger_transaction x WHERE x.transaction_ref = s.transaction_ref),
        (SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref), s.entry_side, s.amount, 'USD');

MERGE INTO ledger_transaction t USING (
    SELECT 'OPENING-DEMO-ALICE-CHK' transaction_ref FROM dual UNION ALL
    SELECT 'OPENING-DEMO-ALICE-SAV' FROM dual UNION ALL
    SELECT 'OPENING-DEMO-BOB-CHK' FROM dual UNION ALL
    SELECT 'OPENING-DEMO-RILEY-CHK' FROM dual
) s ON (t.transaction_ref = s.transaction_ref)
WHEN MATCHED THEN UPDATE SET t.transaction_type = 'OPENING_BALANCE', t.status = 'POSTED',
    t.occurred_at = TIMESTAMP '2026-01-01 00:00:00'
WHEN NOT MATCHED THEN INSERT (transaction_ref, transaction_type, status, occurred_at)
VALUES (s.transaction_ref, 'OPENING_BALANCE', 'POSTED', TIMESTAMP '2026-01-01 00:00:00');

MERGE INTO ledger_entry t USING (
    SELECT tx.transaction_id, a.account_id, 'C' entry_side, 52931.73 amount
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-ALICE-CHK' AND a.account_ref = 'ACC-DEMO-ALICE-CHK'
    UNION ALL
    SELECT tx.transaction_id, a.account_id, 'D', 52931.73
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-ALICE-CHK' AND a.account_ref = 'ACC-DEMO-CLEARING'
    UNION ALL
    SELECT tx.transaction_id, a.account_id, 'C', 17068.27
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-ALICE-SAV' AND a.account_ref = 'ACC-DEMO-ALICE-SAV'
    UNION ALL
    SELECT tx.transaction_id, a.account_id, 'D', 17068.27
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-ALICE-SAV' AND a.account_ref = 'ACC-DEMO-CLEARING'
    UNION ALL
    SELECT tx.transaction_id, a.account_id, 'C', 55809.77
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-BOB-CHK' AND a.account_ref = 'ACC-DEMO-BOB-CHK'
    UNION ALL
    SELECT tx.transaction_id, a.account_id, 'D', 55809.77
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-BOB-CHK' AND a.account_ref = 'ACC-DEMO-CLEARING'
    UNION ALL
    SELECT tx.transaction_id, a.account_id, 'C', 5000.00
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-RILEY-CHK' AND a.account_ref = 'ACC-DEMO-RILEY-CHK'
    UNION ALL
    SELECT tx.transaction_id, a.account_id, 'D', 5000.00
    FROM ledger_transaction tx CROSS JOIN financial_account a
    WHERE tx.transaction_ref = 'OPENING-DEMO-RILEY-CHK' AND a.account_ref = 'ACC-DEMO-CLEARING'
) s ON (t.transaction_id = s.transaction_id AND t.account_id = s.account_id AND t.entry_side = s.entry_side)
WHEN MATCHED THEN UPDATE SET t.amount = s.amount, t.currency_code = 'USD'
WHEN NOT MATCHED THEN INSERT (transaction_id, account_id, entry_side, amount, currency_code)
VALUES (s.transaction_id, s.account_id, s.entry_side, s.amount, 'USD');

MERGE INTO credit_application t USING (
    SELECT 'APP-DEMO-001' application_ref, 'SYNTH-PERSON-001' party_ref, 12000.00 requested_amount, 'APPROVED' application_status, TIMESTAMP '2026-05-20 11:00:00' submitted_at FROM dual UNION ALL
    SELECT 'APP-DEMO-002', 'SYNTH-PERSON-002', 3500.00, 'UNDER_REVIEW', TIMESTAMP '2026-12-08 09:30:00' FROM dual
) s ON (t.application_ref = s.application_ref)
WHEN NOT MATCHED THEN INSERT (application_ref, applicant_party_id, requested_amount, currency_code, application_status, submitted_at)
VALUES (s.application_ref, (SELECT p.party_id FROM party p WHERE p.external_ref = s.party_ref), s.requested_amount, 'USD', s.application_status, s.submitted_at);

MERGE INTO credit_decision t USING (
    SELECT 'APP-DEMO-001' application_ref, 'APPROVED' decision_code, TIMESTAMP '2026-05-22 13:00:00' decisioned_at FROM dual UNION ALL
    SELECT 'APP-DEMO-002', 'PENDING_REVIEW', TIMESTAMP '2026-12-08 10:00:00' FROM dual
) s ON (t.application_id = (SELECT a.application_id FROM credit_application a WHERE a.application_ref = s.application_ref)
        AND t.decision_code = s.decision_code)
WHEN NOT MATCHED THEN INSERT (application_id, decision_code, decisioned_at, reason_code)
VALUES ((SELECT a.application_id FROM credit_application a WHERE a.application_ref = s.application_ref), s.decision_code, s.decisioned_at, 'SYNTHETIC_DEMO');

MERGE INTO loan_account t USING (
    SELECT 'ACC-DEMO-ALICE-LOAN' account_ref, 'APP-DEMO-001' application_ref FROM dual
) s ON (t.application_id = (SELECT a.application_id FROM credit_application a WHERE a.application_ref = s.application_ref))
WHEN NOT MATCHED THEN INSERT (account_id, application_id, principal_amount, annual_rate, maturity_date)
VALUES ((SELECT a.account_id FROM financial_account a WHERE a.account_ref = s.account_ref),
        (SELECT a.application_id FROM credit_application a WHERE a.application_ref = s.application_ref),
        12000.00, 0.084000, DATE '2029-06-01');

MERGE INTO repayment_schedule t USING (
    SELECT l.loan_account_id, 1 installment_number, DATE '2026-12-01' due_date, 500.00 due_amount
    FROM loan_account l JOIN credit_application c ON c.application_id = l.application_id WHERE c.application_ref = 'APP-DEMO-001'
    UNION ALL
    SELECT l.loan_account_id, 2, DATE '2027-01-01', 500.00
    FROM loan_account l JOIN credit_application c ON c.application_id = l.application_id WHERE c.application_ref = 'APP-DEMO-001'
) s ON (t.loan_account_id = s.loan_account_id AND t.installment_number = s.installment_number)
WHEN MATCHED THEN UPDATE SET t.due_date = s.due_date, t.due_amount = s.due_amount,
    t.status = CASE WHEN s.installment_number = 1 THEN 'PAID' ELSE 'DUE' END
WHEN NOT MATCHED THEN INSERT (loan_account_id, installment_number, due_date, due_amount, status)
VALUES (s.loan_account_id, s.installment_number, s.due_date, s.due_amount, CASE WHEN s.installment_number = 1 THEN 'PAID' ELSE 'DUE' END);

MERGE INTO loan_payment t USING (
    SELECT 'PAY-DEMO-001' payment_ref, l.loan_account_id
    FROM loan_account l JOIN credit_application c ON c.application_id = l.application_id
    WHERE c.application_ref = 'APP-DEMO-001'
) s ON (t.payment_ref = s.payment_ref)
WHEN NOT MATCHED THEN INSERT (payment_ref, loan_account_id, payment_amount, currency_code, paid_at, status)
VALUES (s.payment_ref, s.loan_account_id, 500.00, 'USD', TIMESTAMP '2026-12-10 08:00:00', 'POSTED');

MERGE INTO payment_allocation t USING (
    SELECT p.payment_id, r.installment_id
    FROM loan_payment p
    JOIN loan_account l ON l.loan_account_id = p.loan_account_id
    JOIN credit_application c ON c.application_id = l.application_id
    JOIN repayment_schedule r ON r.loan_account_id = l.loan_account_id AND r.installment_number = 1
    WHERE p.payment_ref = 'PAY-DEMO-001' AND c.application_ref = 'APP-DEMO-001'
) s ON (t.payment_id = s.payment_id AND t.installment_id = s.installment_id)
WHEN NOT MATCHED THEN INSERT (payment_id, installment_id, allocated_amount)
VALUES (s.payment_id, s.installment_id, 500.00);

MERGE INTO rewards_program t USING (
    SELECT 'DEMO-REWARDS-01' program_code, 'Sample Points Club' program_name FROM dual
) s ON (t.program_code = s.program_code)
WHEN NOT MATCHED THEN INSERT (program_code, program_name, points_currency, status)
VALUES (s.program_code, s.program_name, 'POINTS', 'ACTIVE');

MERGE INTO rewards_account t USING (
    SELECT 'SYNTH-PERSON-001' party_ref FROM dual UNION ALL
    SELECT 'SYNTH-PERSON-002' FROM dual
) s ON (t.party_id = (SELECT p.party_id FROM party p WHERE p.external_ref = s.party_ref)
        AND t.program_id = (SELECT r.program_id FROM rewards_program r WHERE r.program_code = 'DEMO-REWARDS-01'))
WHEN NOT MATCHED THEN INSERT (party_id, program_id, enrolled_at, status)
VALUES ((SELECT p.party_id FROM party p WHERE p.external_ref = s.party_ref),
        (SELECT r.program_id FROM rewards_program r WHERE r.program_code = 'DEMO-REWARDS-01'), TIMESTAMP '2026-03-01 09:00:00', 'ACTIVE');

MERGE INTO rewards_partner t USING (
    SELECT 'DEMO-PARTNER-01' partner_code, 'Sample Market' partner_name FROM dual
) s ON (t.partner_code = s.partner_code)
WHEN NOT MATCHED THEN INSERT (partner_code, partner_name, status)
VALUES (s.partner_code, s.partner_name, 'ACTIVE');

MERGE INTO points_ledger t USING (
    SELECT 'REW-EVT-DEMO-001' event_ref, ra.rewards_account_id, 'EARN' event_type, 250 points_delta
    FROM rewards_account ra JOIN party p ON p.party_id = ra.party_id WHERE p.external_ref = 'SYNTH-PERSON-001'
    UNION ALL
    SELECT 'REW-EVT-DEMO-002', ra.rewards_account_id, 'REDEEM', -100
    FROM rewards_account ra JOIN party p ON p.party_id = ra.party_id WHERE p.external_ref = 'SYNTH-PERSON-001'
    UNION ALL
    SELECT 'REW-EVT-DEMO-003', ra.rewards_account_id, 'EARN', 80
    FROM rewards_account ra JOIN party p ON p.party_id = ra.party_id WHERE p.external_ref = 'SYNTH-PERSON-002'
) s ON (t.event_ref = s.event_ref)
WHEN NOT MATCHED THEN INSERT (rewards_account_id, event_ref, event_type, points_delta, occurred_at)
VALUES (s.rewards_account_id, s.event_ref, s.event_type, s.points_delta, TIMESTAMP '2026-12-09 12:00:00');

MERGE INTO rewards_redemption t USING (
    SELECT 'REDEEM-DEMO-001' redemption_ref, ra.rewards_account_id, rp.partner_id
    FROM rewards_account ra
    JOIN party p ON p.party_id = ra.party_id
    JOIN rewards_program r ON r.program_id = ra.program_id
    CROSS JOIN rewards_partner rp
    WHERE p.external_ref = 'SYNTH-PERSON-001' AND r.program_code = 'DEMO-REWARDS-01' AND rp.partner_code = 'DEMO-PARTNER-01'
) s ON (t.redemption_ref = s.redemption_ref)
WHEN NOT MATCHED THEN INSERT (redemption_ref, rewards_account_id, partner_id, points_spent, status, redeemed_at)
VALUES (s.redemption_ref, s.rewards_account_id, s.partner_id, 100, 'COMPLETED', TIMESTAMP '2026-12-09 12:00:00');

MERGE INTO corporate_portfolio t USING (
    SELECT 'PORT-DEMO-001' portfolio_ref FROM dual
) s ON (t.portfolio_ref = s.portfolio_ref)
WHEN NOT MATCHED THEN INSERT (portfolio_ref, owner_party_id, base_currency, status, opened_at)
VALUES (s.portfolio_ref, (SELECT p.party_id FROM party p WHERE p.external_ref = 'SYNTH-CORP-001'), 'USD', 'ACTIVE', TIMESTAMP '2026-03-01 08:30:00');

MERGE INTO investment_instrument t USING (
    SELECT 'SYNTH' instrument_symbol, 'EQUITY' instrument_type, 'Synthetic Example Issuer' issuer_name FROM dual UNION ALL
    SELECT 'DEMO-BOND', 'BOND', 'Sample Treasury Issuer' FROM dual
) s ON (t.instrument_symbol = s.instrument_symbol AND t.instrument_type = s.instrument_type)
WHEN NOT MATCHED THEN INSERT (instrument_symbol, instrument_type, issuer_name, currency_code)
VALUES (s.instrument_symbol, s.instrument_type, s.issuer_name, 'USD');

MERGE INTO trade_order t USING (
    SELECT 'TRADE-DEMO-001' trade_ref FROM dual
) s ON (t.trade_ref = s.trade_ref)
WHEN MATCHED THEN UPDATE SET t.order_status = 'FILLED'
WHEN NOT MATCHED THEN INSERT (trade_ref, portfolio_id, instrument_id, side_code, quantity, order_status, ordered_at)
VALUES (s.trade_ref, (SELECT portfolio_id FROM corporate_portfolio WHERE portfolio_ref = 'PORT-DEMO-001'),
        (SELECT instrument_id FROM investment_instrument WHERE instrument_symbol = 'SYNTH' AND instrument_type = 'EQUITY'),
        'B', 12.500000, 'FILLED', TIMESTAMP '2026-12-05 10:00:00');

MERGE INTO trade_execution t USING (
    SELECT 'EXEC-DEMO-001' execution_ref FROM dual
) s ON (t.execution_ref = s.execution_ref)
WHEN NOT MATCHED THEN INSERT (order_id, execution_ref, executed_quantity, execution_price, executed_at)
VALUES ((SELECT order_id FROM trade_order WHERE trade_ref = 'TRADE-DEMO-001'), s.execution_ref,
        12.500000, 100.25000000, TIMESTAMP '2026-12-05 10:05:00');

MERGE INTO portfolio_position t USING (
    SELECT DATE '2026-12-05' as_of_date FROM dual
) s ON (t.portfolio_id = (SELECT portfolio_id FROM corporate_portfolio WHERE portfolio_ref = 'PORT-DEMO-001')
        AND t.instrument_id = (SELECT instrument_id FROM investment_instrument WHERE instrument_symbol = 'SYNTH' AND instrument_type = 'EQUITY')
        AND t.as_of_date = s.as_of_date)
WHEN NOT MATCHED THEN INSERT (portfolio_id, instrument_id, as_of_date, quantity)
VALUES ((SELECT portfolio_id FROM corporate_portfolio WHERE portfolio_ref = 'PORT-DEMO-001'),
        (SELECT instrument_id FROM investment_instrument WHERE instrument_symbol = 'SYNTH' AND instrument_type = 'EQUITY'), s.as_of_date, 12.500000);

MERGE INTO valuation_snapshot t USING (
    SELECT DATE '2026-12-05' as_of_date FROM dual
) s ON (t.portfolio_id = (SELECT portfolio_id FROM corporate_portfolio WHERE portfolio_ref = 'PORT-DEMO-001')
        AND t.as_of_date = s.as_of_date AND t.currency_code = 'USD')
WHEN NOT MATCHED THEN INSERT (portfolio_id, as_of_date, market_value, currency_code)
VALUES ((SELECT portfolio_id FROM corporate_portfolio WHERE portfolio_ref = 'PORT-DEMO-001'), s.as_of_date, 1253.13, 'USD');

MERGE INTO privacy_preference t USING (
    SELECT 'SYNTH-PERSON-001' party_ref FROM dual UNION ALL
    SELECT 'SYNTH-PERSON-002' FROM dual
) s ON (t.party_id = (SELECT p.party_id FROM party p WHERE p.external_ref = s.party_ref) AND t.purpose_code = 'PRODUCT_UPDATES')
WHEN NOT MATCHED THEN INSERT (party_id, purpose_code, preference_code, recorded_at)
VALUES ((SELECT p.party_id FROM party p WHERE p.external_ref = s.party_ref), 'PRODUCT_UPDATES', 'OPT_IN', TIMESTAMP '2026-04-01 12:00:00');

MERGE INTO data_subject_request t USING (
    SELECT 'DSR-DEMO-001' request_ref FROM dual
) s ON (t.request_ref = s.request_ref)
WHEN NOT MATCHED THEN INSERT (request_ref, party_id, request_type, request_status, received_at)
VALUES (s.request_ref, (SELECT p.party_id FROM party p WHERE p.external_ref = 'SYNTH-PERSON-003'), 'ACCESS', 'RECEIVED', TIMESTAMP '2026-12-11 09:00:00');

MERGE INTO etl_batch_run t USING (
    SELECT 'DEMO-BATCH-RETAIL-20261212' batch_id, 'retail_banking' domain_code FROM dual UNION ALL
    SELECT 'DEMO-BATCH-CREDIT-20261212', 'credit_loans' FROM dual UNION ALL
    SELECT 'DEMO-BATCH-REWARDS-20261212', 'rewards' FROM dual UNION ALL
    SELECT 'DEMO-BATCH-INVEST-20261212', 'corporate_investments' FROM dual
) s ON (t.batch_id = s.batch_id)
WHEN NOT MATCHED THEN INSERT (batch_id, domain_code, run_status, started_at, finished_at, input_rows, accepted_rows, rejected_rows)
VALUES (s.batch_id, s.domain_code, 'SUCCESS', TIMESTAMP '2026-12-12 06:00:00', TIMESTAMP '2026-12-12 06:01:00', 2, 1, 1);

MERGE INTO etl_batch_file t USING (
    SELECT 'DEMO-BATCH-RETAIL-20261212' batch_id, 'retail_daily_demo.csv' source_name FROM dual UNION ALL
    SELECT 'DEMO-BATCH-CREDIT-20261212', 'credit_daily_demo.csv' FROM dual UNION ALL
    SELECT 'DEMO-BATCH-REWARDS-20261212', 'rewards_daily_demo.csv' FROM dual UNION ALL
    SELECT 'DEMO-BATCH-INVEST-20261212', 'investments_daily_demo.csv' FROM dual
) s ON (t.batch_id = s.batch_id AND t.source_name = s.source_name)
WHEN NOT MATCHED THEN INSERT (batch_id, source_name, content_sha256, row_count, load_status)
VALUES (s.batch_id, s.source_name, RPAD('D', 64, '0'), 2, 'LOADED');

MERGE INTO etl_reject t USING (
    SELECT 'DEMO-BATCH-RETAIL-20261212' batch_id, 'retail_daily_demo.csv' source_name, 3 source_row_number FROM dual
) s ON (t.batch_id = s.batch_id AND t.source_name = s.source_name AND t.source_row_number = s.source_row_number)
WHEN NOT MATCHED THEN INSERT (batch_id, source_name, source_row_number, reason_code, created_at)
VALUES (s.batch_id, s.source_name, s.source_row_number, 'INVALID_AMOUNT', TIMESTAMP '2026-12-12 06:00:30');

MERGE INTO etl_watermark t USING (
    SELECT 'retail_banking' domain_code FROM dual UNION ALL
    SELECT 'credit_loans' FROM dual UNION ALL
    SELECT 'rewards' FROM dual UNION ALL
    SELECT 'corporate_investments' FROM dual
) s ON (t.domain_code = s.domain_code)
WHEN MATCHED THEN UPDATE SET t.watermark_value = '2026-12-12T00:00:00Z', t.updated_at = TIMESTAMP '2026-12-12 06:01:00'
WHEN NOT MATCHED THEN INSERT (domain_code, watermark_value, updated_at)
VALUES (s.domain_code, '2026-12-12T00:00:00Z', TIMESTAMP '2026-12-12 06:01:00');

MERGE INTO etl_data_quality_result t USING (
    SELECT 'DEMO-BATCH-RETAIL-20261212' batch_id, 'REQUIRED_FIELDS_PRESENT' rule_code FROM dual UNION ALL
    SELECT 'DEMO-BATCH-CREDIT-20261212', 'REQUIRED_FIELDS_PRESENT' FROM dual UNION ALL
    SELECT 'DEMO-BATCH-REWARDS-20261212', 'REQUIRED_FIELDS_PRESENT' FROM dual UNION ALL
    SELECT 'DEMO-BATCH-INVEST-20261212', 'REQUIRED_FIELDS_PRESENT' FROM dual
) s ON (t.batch_id = s.batch_id AND t.rule_code = s.rule_code)
WHEN NOT MATCHED THEN INSERT (batch_id, rule_code, result_status, failed_rows, checked_at)
VALUES (s.batch_id, s.rule_code, 'PASSED', 0, TIMESTAMP '2026-12-12 06:00:45');

MERGE INTO api_audit_event t USING (
    SELECT 'DEMO-REQUEST-001' request_id FROM dual
) s ON (t.request_id = s.request_id)
WHEN NOT MATCHED THEN INSERT (request_id, route_template, http_method, status_code, duration_ms, occurred_at)
VALUES (s.request_id, '/api/v1/overview', 'GET', 200, 14.25, TIMESTAMP '2026-12-12 06:02:00');

COMMIT;
