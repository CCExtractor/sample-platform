from importlib import reload
from unittest import mock

from flask import g

from mod_auth.models import Role
from mod_home.models import CCExtractorVersion
from mod_sample.media_info_parser import InvalidMediaInfoError
from mod_sample.models import Sample, Tag
from tests.base import BaseTestCase
from tests.test_auth.test_controllers import MockUser


def raise_media_exception():
    """Raise error about failed media info generation."""
    raise InvalidMediaInfoError('Could not generate media info')


class TestControllers(BaseTestCase):
    """Test sample pages."""

    def test_root(self):
        """Test the access of the sample index page."""
        response = self.app.test_client().get('/sample/')
        self.assertEqual(response.status_code, 200)
        self.assert_template_used('sample/index.html')

    @mock.patch('mod_sample.media_info_parser.MediaInfoFetcher')
    def test_sample_pass(self, mock_media):
        """Test the access and data of the passed sample info page."""
        import mod_sample.controllers
        reload(mod_sample.controllers)
        response = self.app.test_client().get('/sample/sample1')
        self.assertEqual(response.status_code, 200)
        self.assert_template_used('sample/sample_info.html')
        sample = Sample.query.filter(Sample.sha == 'sample1').first()
        mock_media.assert_called_with(sample)
        self.assertIn(sample.sha, str(response.data))
        self.assertIn('Repository: Pass', str(response.data))
        self.assertIn('Last release: Pass', str(response.data))

    @mock.patch('mod_sample.media_info_parser.MediaInfoFetcher')
    def test_sample_fail(self, mock_media):
        """Test the access and data of the failed sample info page."""
        version = CCExtractorVersion('1.3', '2015-02-27T19:35:32Z', 'abcdefgh')
        g.db.add(version)
        g.db.commit()
        import mod_sample.controllers
        reload(mod_sample.controllers)
        response = self.app.test_client().get('/sample/sample2')
        self.assertEqual(response.status_code, 200)
        self.assert_template_used('sample/sample_info.html')
        sample = Sample.query.filter(Sample.sha == 'sample2').first()
        mock_media.assert_called_with(sample)
        self.assertIn('Repository: Pass', str(response.data))
        self.assertIn('Last release: Fail', str(response.data))

    @mock.patch('mod_sample.media_info_parser.MediaInfoFetcher')
    def test_sample_create_xml(self, mock_media):
        """Test sample loading."""
        import mod_sample.controllers
        reload(mod_sample.controllers)
        sample = Sample.query.filter(Sample.sha == 'sample1').first()
        from unittest.mock import Mock
        media_info_fetcher = mock_media(sample)
        media_info_fetcher.get_media_info.side_effect = raise_media_exception
        response = self.app.test_client().get('/sample/sample1')
        self.assertEqual(response.status_code, 200)
        self.assert_template_used('sample/sample_info.html')

    def test_sample_id(self):
        """Test if Sample Id would be returned."""
        response = self.app.test_client().get('/sample/1')
        self.assertEqual(response.status_code, 200)
        self.assert_template_used('sample/sample_info.html')

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample(self, mock_g, mock_sample, mock_serve_download):
        """Test function download_sample."""
        from mod_sample.controllers import download_sample

        mock_g.user = MockUser(id=1, role="None")
        response = download_sample(1)

        self.assertEqual(response, mock_serve_download())
        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample_raise_exception(self, mock_g, mock_sample, mock_serve_download):
        """Test function download_sample to raise SampleNotFoundException."""
        from mod_sample.controllers import (SampleNotFoundException,
                                            download_sample)

        mock_sample.query.filter.return_value.first.return_value = None
        mock_g.user = MockUser(id=1, role="None")

        with self.assertRaises(SampleNotFoundException):
            download_sample(1)

        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)
        mock_serve_download.assert_not_called()

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_sample.controllers.os')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample_media_info(self, mock_g, mock_os, mock_sample, mock_serve_download):
        """Test function download_sample_media_info."""
        from mod_sample.controllers import download_sample_media_info

        mock_g.user = MockUser(id=1, role="None")
        response = download_sample_media_info(1)

        self.assertEqual(response, mock_serve_download())
        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)
        mock_os.path.isfile.assert_called_once()

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_sample.controllers.os')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample_media_info_path_wrong(self, mock_g, mock_os, mock_sample, mock_serve_download):
        """Test function download_sample_media_info with wrong path for media info."""
        from mod_sample.controllers import (SampleNotFoundException,
                                            download_sample_media_info)

        mock_os.path.isfile.return_value = False
        mock_g.user = MockUser(id=1, role="None")

        with self.assertRaises(SampleNotFoundException):
            download_sample_media_info(1)

        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)
        mock_os.path.isfile.assert_called_once()

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_sample.controllers.os')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample_media_info_sample_not_found(self, mock_g, mock_os, mock_sample, mock_serve_download):
        """Test function download_sample_media_info to raise SampleNotFoundException."""
        from mod_sample.controllers import (SampleNotFoundException,
                                            download_sample_media_info)

        mock_sample.query.filter.return_value.first.return_value = None
        mock_g.user = MockUser(id=1, role="None")

        with self.assertRaises(SampleNotFoundException):
            download_sample_media_info(1)

        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)
        mock_os.path.isfile.assert_not_called()

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_sample.controllers.ExtraFile')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample_additional(self, mock_g, mock_extra, mock_sample, mock_serve_download):
        """Test function download_sample_additional."""
        from mod_sample.controllers import download_sample_additional

        mock_g.user = MockUser(id=1, role="None")

        response = download_sample_additional(1, 1)

        self.assertEqual(response, mock_serve_download())
        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)
        mock_extra.query.filter.assert_called_once_with(
            mock_extra.id == 1, mock_extra.sample_id == mock_sample.query.filter().first().id
        )

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_sample.controllers.ExtraFile')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample_additional_sample_not_found(self, mock_g, mock_extra, mock_sample, mock_serve_download):
        """Test function download_sample_additional to raise SampleNotFoundException."""
        from mod_sample.controllers import (SampleNotFoundException,
                                            download_sample_additional)

        mock_sample.query.filter.return_value.first.return_value = None
        mock_g.user = MockUser(id=1, role="None")

        with self.assertRaises(SampleNotFoundException):
            download_sample_additional(1, 1)

        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)
        mock_extra.query.filter.assert_not_called()

    @mock.patch('mod_sample.controllers.serve_file_download')
    @mock.patch('mod_sample.controllers.Sample')
    @mock.patch('mod_sample.controllers.ExtraFile')
    @mock.patch('mod_auth.controllers.g')
    def test_download_sample_additional_extrafile_not_found(self, mock_g, mock_extra, mock_sample, mock_serve_download):
        """Test function download_sample_additional to raise SampleNotFoundException when extra file not found."""
        from mod_sample.controllers import (SampleNotFoundException,
                                            download_sample_additional)

        mock_extra.query.filter.return_value.first.return_value = None
        mock_g.user = MockUser(id=1, role="None")

        with self.assertRaises(SampleNotFoundException):
            download_sample_additional(1, 1)

        mock_sample.query.filter.assert_called_once_with(mock_sample.id == 1)
        mock_extra.query.filter.assert_called_once_with(
            mock_extra.id == 1, mock_extra.sample_id == mock_sample.query.filter().first().id
        )

    def test_edit_sample(self):
        """Check if it will edit a sample."""
        self.create_user_with_role(self.user.name, self.user.email, self.user.password, Role.admin)

        with self.app.test_client() as c:
            c.post('/account/login', data=self.create_login_form_data(self.user.email, self.user.password))
            c.post('/sample/edit/1',
                   data=dict(notes="mp4", parameters="-latin1", platform='linux', version=1, submit=True))
            sample = Sample.query.filter(Sample.id == 1).first()
            self.assertEqual(sample.upload.notes, 'mp4')
            self.assertEqual(sample.upload.parameters, '-latin1')

    def test_edit_sample_get_request(self):
        """Check the edit sample get form request."""
        self.create_user_with_role(self.user.name, self.user.email, self.user.password, Role.admin)

        with self.app.test_client() as c:
            c.post('/account/login', data=self.create_login_form_data(self.user.email, self.user.password))
            response = c.get('/sample/edit/1')
            self.assertIn("Editing sample with id 1", str(response.data))
            self.assertEqual(response.status_code, 200)

    def test_add_tag(self):
        """Check add tags api endpoint."""
        self.create_user_with_role(self.user.name, self.user.email, self.user.password, Role.admin)

        with self.app.test_client() as c:
            c.post('/account/login', data=self.create_login_form_data(self.user.email, self.user.password))
            response = c.post('/sample/add_tag', data=dict(name="test", description="test_description"))
            self.assertEqual(response.status_code, 200)
            tag = Tag.query.filter(Tag.name == "test", Tag.description == "test_description").first()
            self.assertIsNotNone(tag)

            # Check no addition of tag with same name is allowed
            response = c.post('/sample/add_tag', data=dict(name="test", description="test_description_copy"))
            tag = Tag.query.filter(Tag.name == "test", Tag.description == "test_description_copy").first()
            self.assertIsNone(tag)

    def test_extra_file_cross_sample_rejected(self):
        """Ensure download and delete reject an ExtraFile belonging to another sample."""
        from mod_sample.models import ExtraFile

        self.create_user_with_role(self.user.name, self.user.email, self.user.password, Role.admin)
        samples = Sample.query.order_by(Sample.id.asc()).all()
        sample_a, sample_b = samples[0], samples[1]
        extra = ExtraFile(sample_b.id, '.srt', 'belongs_to_b')
        g.db.add(extra)
        g.db.commit()

        with self.app.test_client() as c:
            c.post('/account/login', data=self.create_login_form_data(self.user.email, self.user.password))
            download_resp = c.get(f'/sample/download/{sample_a.id}/additional/{extra.id}')
            self.assertEqual(download_resp.status_code, 404)
            delete_resp = c.get(f'/sample/delete/{sample_a.id}/additional/{extra.id}')
            self.assertEqual(delete_resp.status_code, 404)
