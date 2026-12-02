"""Independent browser-cookie model; no site or physical TV is contacted."""
import unittest
from cfg_kanban.tests.test_network_display import Env, Row


class MultipleTVPairingTests(unittest.TestCase):
    def setUp(self):
        self.e=Env();self.addCleanup(self.e.close)
        self.office={};self.a={};self.b={};self.c={}
        values=dict(self.e.profile);values.pop('doctype');values.pop('name')
        values.update(profile_name='Packing display',workstations=[Row(workstation='PACK',enabled=1,display_order=1,idx=1)])
        self.e.add('CFG Kanban Dashboard Profile','PACKING',**values)

    def request(self,jar,method,*args,actor='Guest',**kwargs):
        self.e.local.request.cookies=dict(jar)
        self.e.frappe.session.user=actor
        self.e.cookies.clear()
        result=self.e.net[method](*args,**kwargs)
        for name,(value,options) in self.e.cookies.items():
            if options.get('max_age')==0:jar.pop(name,None)
            else:jar[name]=value
        return result

    def approve(self,pair,name,profile='PROD',**kwargs):
        return self.request(self.office,'register_display',pair['pairing_code'],name,'A',name+' location',profile,
                            actor='OFFICE',**kwargs)

    def test_three_tvs_same_ip_keep_distinct_codes_and_claim_only_their_approval(self):
        pa=self.request(self.a,'begin_pairing');pb=self.request(self.b,'begin_pairing');pc=self.request(self.c,'begin_pairing')
        self.assertEqual(len({p['pairing_code'] for p in (pa,pb,pc)}),3)
        pending=self.e.net['PENDING_COOKIE'];credential=self.e.net['DEVICE_COOKIE']
        self.assertEqual(len({j[pending] for j in (self.a,self.b,self.c)}),3)
        # Approve B first, with A/C still open and polling.
        db=self.approve(pb,'TV B','PACKING')
        self.assertEqual(self.request(self.a,'pairing_status')['state'],'Pending')
        self.assertEqual(self.request(self.c,'pairing_status')['state'],'Pending')
        self.assertEqual(self.request(self.b,'pairing_status')['state'],'Active')
        self.assertNotIn(credential,self.a);self.assertNotIn(credential,self.c)
        rb=self.request(self.b,'display_data')
        self.assertEqual(rb['device']['name'],'TV B');self.assertEqual(rb['profile']['title'],'Packing display')
        da=self.approve(pa,'TV A');self.request(self.a,'pairing_status')
        dc=self.approve(pc,'TV C');self.request(self.c,'pairing_status')
        self.assertEqual(len({j[credential] for j in (self.a,self.b,self.c)}),3)
        for jar,label in [(self.a,'TV A'),(self.b,'TV B'),(self.c,'TV C')]:
            response=self.request(jar,'display_data')
            self.assertEqual(response['state'],'Active');self.assertEqual(response['device']['name'],label)
        self.assertEqual(len(self.e.data[self.e.net['DEVICE']]),3)

    def test_duplicate_approval_never_activates_another_waiting_tv(self):
        pa=self.request(self.a,'begin_pairing');self.request(self.b,'begin_pairing')
        self.approve(pa,'TV A')
        with self.assertRaisesRegex(ValueError,'already been authorized'):self.approve(pa,'TV B')
        self.assertEqual(self.request(self.b,'pairing_status')['state'],'Pending')
        self.assertNotIn(self.e.net['DEVICE_COOKIE'],self.b)
        self.request(self.a,'pairing_status')
        events=len(self.e.data[self.e.net['EVENT']]);self.request(self.a,'pairing_status')
        self.assertEqual(len(self.e.data[self.e.net['EVENT']]),events)

    def test_selected_existing_device_cannot_be_replaced_without_explicit_confirmation(self):
        pa=self.request(self.a,'begin_pairing');da=self.approve(pa,'TV A');self.request(self.a,'pairing_status')
        pb=self.request(self.b,'begin_pairing')
        before=list(self.e.writes)
        with self.assertRaisesRegex(ValueError,'Confirm replacement'):
            self.approve(pb,'TV B',replace_device=da['device'],reason='another TV')
        self.assertEqual(self.e.writes,before)
        self.assertEqual(self.request(self.a,'display_data')['state'],'Active')
        self.assertEqual(self.request(self.b,'pairing_status')['state'],'Pending')
        self.assertEqual(len(self.e.data[self.e.net['DEVICE']]),1)

    def test_explicit_repair_revokes_only_the_selected_device_and_preserves_other_tvs(self):
        pa=self.request(self.a,'begin_pairing');da=self.approve(pa,'TV A');self.request(self.a,'pairing_status')
        pb=self.request(self.b,'begin_pairing');self.approve(pb,'TV B');self.request(self.b,'pairing_status')
        pc=self.request(self.c,'begin_pairing')
        self.approve(pc,'Replacement A',replace_device=da['device'],replace_confirmed=1,reason='TV A hardware replaced')
        self.request(self.c,'pairing_status')
        self.assertEqual(self.request(self.a,'display_data')['state'],'Revoked')
        self.assertEqual(self.request(self.b,'display_data')['state'],'Active')
        self.assertEqual(self.request(self.c,'display_data')['device']['name'],'Replacement A')
        self.assertEqual(len(self.e.data[self.e.net['DEVICE']]),2)

    def test_shared_ip_supports_bounded_setup_burst_and_keeps_cookie_owner_on_reload(self):
        jars=[{} for _ in range(60)]
        codes=[self.request(j,'begin_pairing')['pairing_code'] for j in jars]
        self.assertEqual(len(set(codes)),60)
        # Reloads reuse each originating request, without consuming another slot.
        for jar,code in zip(jars,codes):self.assertEqual(self.request(jar,'begin_pairing')['pairing_code'],code)
        with self.assertRaisesRegex(ValueError,'limit'):self.request({},'begin_pairing')

    def test_invalid_pairing_ip_limit_fails_closed(self):
        for value in (0,2,121,'invalid'):
            self.e.frappe.conf['cfg_display_pairing_ip_limit']=value
            with self.assertRaisesRegex(ValueError,'cfg_display_pairing_ip_limit'):
                self.e.net['_pairing_ip_limit']()
        for value in (3,60,'120'):
            self.e.frappe.conf['cfg_display_pairing_ip_limit']=value
            self.assertEqual(self.e.net['_pairing_ip_limit'](),int(value))

if __name__=='__main__':unittest.main()
