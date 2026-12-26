"""Shared-tag continuation with Frappe-like Documents, not dict-based Doc doubles.

ERP adapters and row-lock modelling are inherited from the existing pool fixture.
Native Bench transaction and worker acceptance remain separate checks.
"""
import copy
import unittest
from unittest.mock import patch

from cfg_kanban.tests import test_certificate_output_pool as fixtures

RUN, OUTPUT, HU = fixtures.RUN, fixtures.OUTPUT, fixtures.HU


class CFGCertificateOutput:
    """Document protocol used by the service; deliberately no mapping protocol."""
    def __init__(self, document):
        self.document = document

    def __getattr__(self, name):
        if name in ('keys', 'items', 'values'):
            raise AttributeError(name)
        return getattr(self.document, name)

    def get(self, name, default=None):
        return self.document.get(name, default)

    def as_dict(self):
        return self.document.as_dict()


class QueryRow(dict):
    __getattr__ = dict.get


class SharedTagDocumentTests(unittest.TestCase):
    def setUp(self):
        self.h = fixtures.PendingPoolTests(methodName='runTest')
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        original = self.h.frappe.get_doc
        def get_doc(doctype, *args, **kwargs):
            document = original(doctype, *args, **kwargs)
            return CFGCertificateOutput(document) if doctype == OUTPUT else document
        self.h.frappe.get_doc = get_doc

    def posted_head(self):
        h = self.h
        h.two_finished(auto=False)
        h.next_run(name='THIRD', qty=10)
        h.report_for('THIRD', qty=10, token='THIRD-REPORT')
        h.finish_for('THIRD')
        h.post_source()
        h.deferred.execute('RUN')
        head_entry = h.frappe.get_doc('Stock Entry', h.data[RUN]['RUN'].repack_stock_entry)
        head_entry.submit()
        self.assertEqual(h.data[RUN]['RUN'].status, 'Completed')
        self.assertEqual(h.data[HU]['OUT'].current_qty, 5)
        self.assertEqual(h.data[HU]['MADE'].current_qty, 95)

    def test_locked_document_validates_after_head_posting_without_rewriting_evidence(self):
        self.posted_head()
        h = self.h
        before = copy.deepcopy(h.data[OUTPUT])
        groups = h.subject.outputs(h.frappe.get_doc(RUN, 'SECOND'))
        document = h.frappe.get_doc(OUTPUT, groups[0].name)
        with self.assertRaisesRegex(TypeError, 'not iterable'):
            dict(document)
        # This calls the actual locked-Document path from material.ready().
        self.assertTrue(h.subject.ready(h.frappe.get_doc(RUN, 'SECOND')))
        self.assertEqual(h.data[OUTPUT], before)
        self.assertEqual(h.data[HU]['MADE'].current_qty, 95)

    def test_authorized_retry_prepares_each_draft_once_then_posts_in_sequence(self):
        self.posted_head()
        h = self.h
        earlier = copy.deepcopy(h.data[RUN]['RUN'])
        # Model the already-retained production failure, with the worker's real
        # savepoint rollback and Failed state. No direct state/stock edits.
        original = h.pool.validate_destination
        def unavailable(run, group, pool=None):
            if run.name == 'SECOND':
                raise TypeError("'CFGCertificateOutput' object is not iterable")
            return original(run, group, pool)
        with patch.object(h.pool, 'validate_destination', unavailable):
            h.deferred.execute('SECOND')
        self.assertEqual(h.data[RUN]['SECOND'].settlement_state, 'Failed')
        self.assertFalse(h.data[RUN]['SECOND'].repack_stock_entry)
        self.assertEqual(h.data[HU]['MADE'].current_qty, 95)
        h.deferred.execute('THIRD')
        self.assertEqual(h.data[RUN]['THIRD'].settlement_state, 'Queued')
        self.assertIn('SECOND', h.data[RUN]['THIRD'].settlement_message)
        args = ('SECOND', 'Retry after repairing shared-tag Document conversion', 'pool-document-retry-123456', 'TOKEN')
        self.assertTrue(h.deferred.retry_settlement(*args)['queued'])
        self.assertTrue(h.deferred.retry_settlement(*args)['duplicate'])
        h.deferred.execute('SECOND')
        second = h.data[RUN]['SECOND']
        self.assertEqual(second.settlement_state, 'Draft Prepared')
        second_entry = second.repack_stock_entry
        self.assertEqual(h.data['Stock Entry'][second_entry].docstatus, 0)
        self.assertEqual(h.data[HU]['OUT'].current_qty, 5)
        self.assertEqual(h.data[HU]['MADE'].current_qty, 95)
        h.deferred.execute('SECOND')
        self.assertEqual(h.data[RUN]['SECOND'].repack_stock_entry, second_entry)
        h.frappe.get_doc('Stock Entry', second_entry).submit()
        self.assertEqual(h.data[HU]['OUT'].current_qty, 10)
        with self.assertRaisesRegex(ValueError, 'pending Certificate'):
            h.subject.assert_no_pending_output_movement(['OUT'])
        h.deferred.execute('THIRD')
        self.assertEqual(h.data[RUN]['THIRD'].settlement_state, 'Draft Prepared')
        h.frappe.get_doc('Stock Entry', h.data[RUN]['THIRD'].repack_stock_entry).submit()
        self.assertEqual(h.data[HU]['OUT'].current_qty, 20)
        self.assertEqual(h.data[HU]['MADE'].current_qty, 80)
        h.subject.assert_no_pending_output_movement(['OUT'])
        h.subject.assert_output_available('OUT')
        self.assertEqual(h.data[RUN]['RUN'], earlier)
        repacks = [row for row in h.data['Stock Entry'].values() if row.purpose == 'Repack']
        self.assertEqual(len(repacks), 3)
        before = (copy.deepcopy(h.data), copy.deepcopy(h.ledger))
        for name in ('RUN', 'SECOND', 'THIRD'):
            h.deferred.execute(name)
            h.process.reconcile_certificate_process(name)
        self.assertEqual((h.data, h.ledger), before)
        self.assertEqual(h.process._issue_output_certificates.call_count, 3)

    def test_release_projection_also_accepts_a_document_and_preserves_signed_groups(self):
        h = self.h
        released = h.pool.released
        seen = []
        def release_document(run, group, output, quantity):
            document = h.frappe.get_doc(OUTPUT, group.name)
            seen.append(document.name)
            return released(run, document, output, quantity)
        with patch.object(h.pool, 'released', release_document):
            self.posted_head()
        self.assertEqual(len(seen), 1)
        self.assertEqual(h.data[HU]['OUT'].current_qty, 5)
        before = len(h.queued)
        h.commit()
        self.assertTrue(any(job[1]['run_name'] == 'SECOND' for job in h.queued[before:]),
            'the next finished increment must be scheduled after posting')

    def test_query_rows_still_work_without_document_methods(self):
        self.posted_head()
        h = self.h
        group = QueryRow(h.subject.outputs(h.frappe.get_doc(RUN, 'SECOND'))[0])
        self.assertFalse(callable(getattr(group, 'as_dict', None)))
        before = copy.deepcopy(group)
        unit = h.pool.validate_destination(h.frappe.get_doc(RUN, 'SECOND'), group)
        self.assertEqual(unit.name, 'OUT')
        self.assertEqual(group, before)
