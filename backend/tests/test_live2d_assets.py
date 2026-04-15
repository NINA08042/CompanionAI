import unittest

from app import create_app
from app.services.avatar_profiles import list_avatar_profiles


class Live2DAssetTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.client = self.app.test_client()

        with self.client.session_transaction() as session:
            session['authenticated'] = True
            session['user_id'] = 'test-user-id'
            session['username'] = 'tester'
            session['email'] = 'tester@example.com'

    def test_local_avatar_profiles_only_expose_hiyori(self):
        profiles = list_avatar_profiles()
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0]['id'], 'hiyori')

        response = self.client.get('/api/avatar/profiles')
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(len(payload['profiles']), 1)
        self.assertEqual(payload['profiles'][0]['id'], 'hiyori')

    def test_live2d_local_assets_are_served_from_current_project(self):
        sdk_response = self.client.get('/live2d-core/pixi.min.js')
        self.assertEqual(sdk_response.status_code, 200)

        model_response = self.client.get('/live2d-model/hiyori_free_t08/hiyori_free_t08.model3.json')
        self.assertEqual(model_response.status_code, 200)


if __name__ == '__main__':
    unittest.main()
