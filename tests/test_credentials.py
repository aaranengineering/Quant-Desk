import unittest
from unittest.mock import patch
from paper_credentials import credentials,keychain_get,SERVICE

class CredentialTests(unittest.TestCase):
    @patch.dict("os.environ",{"ALPACA_PAPER_KEY":"fake-key","ALPACA_PAPER_SECRET":"fake-secret"},clear=True)
    def test_env_pair(self):
        self.assertEqual(credentials(),("fake-key","fake-secret"))

    @patch.dict("os.environ",{"ALPACA_PAPER_KEY":"fake-key"},clear=True)
    def test_partial_env_fails(self):
        with self.assertRaises(ValueError):
            credentials()

    @patch.dict("os.environ",{},clear=True)
    @patch("paper_credentials.keychain_get",side_effect=["fake-key","fake-secret"])
    def test_keychain_pair(self,mock):
        self.assertEqual(credentials(),("fake-key","fake-secret"))

    @patch("paper_credentials.sys.platform","darwin")
    @patch("paper_credentials.subprocess.run")
    def test_no_value_in_command(self,mock):
        mock.return_value.returncode=0
        mock.return_value.stdout="fake-secret\n"
        self.assertEqual(keychain_get("paper-secret"),"fake-secret")
        args=mock.call_args.args[0]
        self.assertNotIn("fake-secret",args)
        self.assertIn(SERVICE,args)

if __name__=="__main__":
    unittest.main()
