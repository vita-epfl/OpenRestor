"""Check correlation and clustered/listener bootstrap on synthetic fixtures only."""
import unittest
import numpy as np
from scipy import stats
from analyze_odaq import bootstrap, corr


class CorrelationTests(unittest.TestCase):
    def test_matches_scipy_with_ties(self):
        x=np.array([1.,3.,3.,4.,2.,8.]);y=np.array([8.,1.,4.,2.,7.,3.])
        self.assertAlmostEqual(corr('spearman',x,y),stats.spearmanr(x,y).statistic,places=12)
        self.assertAlmostEqual(corr('pearson',x,y),stats.pearsonr(x,y).statistic,places=12)
        self.assertAlmostEqual(corr('kendall',x,y),stats.kendalltau(x,y).statistic,places=12)
        self.assertTrue(np.isnan(corr('spearman',x,np.ones(len(x)))))

    def test_bootstrap_is_reproducible_and_uses_real_listener_matrix(self):
        rng=np.random.default_rng(21);data=[];votes={}
        for group in range(6):
            for item in range(5):
                key=(f'trial_{group}',f'item_{item}')
                human=group*5+item+rng.normal(size=26)
                votes[key]=human
                data.append({'source_group':str(group),'trial_id':key[0],'process':key[1],
                             'mos':human.mean(),'oriented':group*5+item})
        first=bootstrap(data,'spearman',votes,n=200,seed=17)
        self.assertEqual(first,bootstrap(data,'spearman',votes,n=200,seed=17))
        self.assertGreater(first[0],.99)
        self.assertEqual(first[3],200)
        self.assertLessEqual(first[1],first[2])


if __name__=='__main__':unittest.main()
