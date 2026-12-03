import 'package:flutter_test/flutter_test.dart';

import 'package:ad_forge/models/product.dart';

void main() {
  group('Product.findByQrId', () {
    test('returns the product with an exact QR identifier', () {
      final product = Product.findByQrId('PROD-S24ULTRA');

      expect(product, isNotNull);
      expect(product!.name, 'Galaxy S24 Ultra');
    });

    test('does not match unknown, partial, or differently-cased identifiers',
        () {
      expect(Product.findByQrId('UNKNOWN'), isNull);
      expect(Product.findByQrId('S24ULTRA'), isNull);
      expect(Product.findByQrId('prod-s24ultra'), isNull);
    });
  });
}
